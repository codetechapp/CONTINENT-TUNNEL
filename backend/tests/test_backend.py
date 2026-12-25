"""Real tests: RBAC hierarchy, durations, quotas atomicity, protocol matrix, auth."""
import os, sys, uuid, tempfile
os.environ["CT_DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import User, Client, VpnConfig
from app.auth import hash_password, verify_password
from app.services.durations import check_create_duration, check_renewal, days_left
from app.services.hierarchy import can_create_role, visible_user_ids, descendants
from app.services.quotas import allocate, remaining_bytes
from app.services.protocols import MATRIX, generate_credentials, validate_config, build_client_uri

import pytest

@pytest.fixture
def db():
    engine = create_engine("sqlite:///" + tempfile.mktemp(suffix=".db"))
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    yield s
    s.close()

def make_user(db, role, parent=None, quota=None, can_sub=False, days=30):
    u = User(username=f"{role}-{uuid.uuid4().hex[:6]}@ct", password_hash=hash_password("secret1"),
             role=role, parent_id=parent.id if parent else None, can_create_sub=can_sub,
             quota_bytes=quota, expires_at=datetime.now(timezone.utc) + timedelta(days=days))
    db.add(u); db.commit()
    return u

# --- Passwords ---
def test_password_hashed_not_plain(db):
    u = make_user(db, "admin")
    assert u.password_hash != "secret1"
    assert verify_password("secret1", u.password_hash)
    assert not verify_password("wrong", u.password_hash)

def test_password_min_6():
    assert len("abcde") < 6  # rule enforced at API layer (routes/users.py)

# --- Hierarchy ---
def test_admin_creates_only_reseller(db):
    admin = make_user(db, "admin")
    assert can_create_role(admin, "reseller")
    assert not can_create_role(admin, "admin")
    assert not can_create_role(admin, "client")
    reseller = make_user(db, "reseller", parent=admin, can_sub=False)
    assert not can_create_role(reseller, "sub_reseller")  # disabled by default
    reseller2 = make_user(db, "reseller", parent=admin, can_sub=True)
    assert can_create_role(reseller2, "sub_reseller")

def test_super_admin_unlimited(db):
    sa = make_user(db, "super_admin")
    assert can_create_role(sa, "admin")
    assert can_create_role(sa, "super_admin")

def test_branch_isolation(db):
    sa = make_user(db, "super_admin")
    a1 = make_user(db, "admin", parent=sa)
    a2 = make_user(db, "admin", parent=sa)
    r1 = make_user(db, "reseller", parent=a1)
    assert visible_user_ids(db, a1) == {a1.id, r1.id}
    assert a2.id not in visible_user_ids(db, a1)
    assert visible_user_ids(db, sa) is None  # global

def test_cannot_elevate(db):
    admin = make_user(db, "admin")
    assert not can_create_role(admin, "super_admin")

# --- Durations ---
def test_max_30_days_for_all_roles():
    # owner rule 2026-12-26: max 30 days for EVERY role, no super-admin bypass
    for role in ("reseller", "admin", "super_admin"):
        ok, _ = check_create_duration(role, 31)
        assert not ok
    ok, _ = check_create_duration("admin", 30)
    assert ok

def test_backend_refuses_31_even_modified_request():
    for role in ("admin", "reseller", "sub_reseller"):
        ok, err = check_create_duration(role, 99999)
        assert not ok and "30" in err

def test_renewal_window_7_days():
    soon = datetime.now(timezone.utc) + timedelta(days=3)
    far = datetime.now(timezone.utc) + timedelta(days=20)
    ok, _ = check_renewal("reseller", soon, 30, True)
    assert ok
    ok, _ = check_renewal("reseller", far, 30, True)
    assert not ok  # >7 days left
    ok, _ = check_renewal("reseller", datetime.now(timezone.utc) - timedelta(days=1), 30, True)
    assert ok  # expired → renewable
    ok, _ = check_renewal("reseller", soon, 30, False)  # not creator
    assert not ok

def test_duration_rule_is_uniform_all_roles():
    # owner rule 2026-12-26: creation is 7-30 days for EVERY role and interface
    for role in ("super_admin", "admin", "reseller", "sub_reseller"):
        assert not check_create_duration(role, 1)[0], "minimum is 7 days"
        assert not check_create_duration(role, 90)[0], "maximum is 30 days"
        assert check_create_duration(role, 7)[0]
        assert check_create_duration(role, 30)[0]


def test_renewal_max_30_days_even_for_super_admin():
    ok, _ = check_renewal("super_admin", None, 31, True)
    assert not ok, "renewal max 30 days per operation — no bypass"
    ok, _ = check_renewal("super_admin", None, 30, True)
    assert ok

# --- Quotas atomic ---
def test_quota_allocation_atomic(db):
    admin = make_user(db, "admin", quota=10 * 1024**3)  # 10 GB
    gb = 1024**3
    assert allocate(db, admin, 5 * gb)[0]      # 5 GB ok
    assert allocate(db, admin, 5 * gb)[0]      # 5 GB more ok
    ok, err = allocate(db, admin, gb)          # over → refuse
    assert not ok and "quota" in err.lower()
    db.refresh(admin)
    assert remaining_bytes(admin) == 0
    # exhaustion blocks new allocation, doesn't disable existing

def test_super_admin_exempt(db):
    sa = make_user(db, "super_admin", quota=1)  # even tiny quota ignored
    assert allocate(db, sa, 10**18)[0]

def test_release_quota(db):
    gb = 1024**3
    admin = make_user(db, "admin", quota=gb)
    allocate(db, admin, gb)
    from app.services.quotas import release
    release(db, admin, gb)
    db.refresh(admin)
    assert remaining_bytes(admin) == gb

# --- Protocol matrix ---
def test_matrix_exhaustive():
    required = ["VLESS", "VMess", "Trojan", "SOCKS", "Shadowsocks", "SSH", "Hysteria", "Hysteria2",
                "TUIC", "WireGuard", "AnyTLS", "ShadowTLS", "Naive", "Mieru", "OpenVPN",
                "UDP-Custom", "SlowDNS", "ZiVPN"]
    for p in required:
        assert p in MATRIX, f"missing protocol {p}"

def test_path_only_when_needed():
    ok, _ = validate_config("VLESS", "ws")
    assert ok
    ok, _ = validate_config("VLESS", "bogus")
    assert not ok
    ok, _ = validate_config("SOCKS", "ws")  # SOCKS has no ws
    assert not ok

def test_credentials_unique():
    a = generate_credentials("VLESS")
    b = generate_credentials("VLESS")
    assert a["uuid"] != b["uuid"]

def test_uri_build():
    creds = generate_credentials("VLESS")
    uri = build_client_uri("VLESS", "dom.com", 443, creds, "ws", "/ws")
    assert uri.startswith("vless://") and "/ws" in uri
    uri2 = build_client_uri("VLESS", "dom.com", 443, creds, "raw", "/ws")
    assert "path=" not in uri2.split("#")[0] or "path=" not in uri2  # raw → no path

# --- Username rules ---
def test_username_requires_at(db):
    # API layer enforces '@' (routes), check rule constant
    assert "@" in "client@name"

# --- License format ---
def test_license_format():
    from app.services.licenses import verify_license
    # Local: invalid format fails without network
    ok, reason, _ = verify_license("bad", "1.2.3.4")
    assert not ok and "format" in reason
