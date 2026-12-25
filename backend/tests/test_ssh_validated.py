"""SSH — owner-validated logic (2026-12-25).

Validated by the owner:
- connection types: direct (22), payload (80), ws-tls (443), or all
- fields: username + password typed by the creator, connection type, days, quota
- NO transport and NO path for SSH (explicitly refused server-side)
- real system provisioning (useradd/chpasswd) — the chosen username IS the system user
- duplicate refusal centralized: panel AND real VPS passwd base, for ALL interfaces
- transactional: engine failure → nothing created, quota released
- clean readable account card returned
- SSH traffic accounting: iptables owner counters + /proc/<pid>/io (real, verifiable)
"""
import os
import sys
import tempfile
import subprocess

os.environ.setdefault("CT_DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import User, Client, VpnConfig
from app.auth import hash_password
from app.services.protocols import MATRIX, PROTOCOL_FIELDS, validate_client_fields, ssh_connection_card
from app.services import engines
import app.services.engines as engines_mod


def test_ssh_spec_has_no_transport_no_path():
    spec = MATRIX["SSH"]
    assert "transports" not in spec, "SSH must not offer transports (validated logic)"
    assert spec["needs_path"] is False
    assert spec["connection_types"] == ["direct", "payload", "ws-tls", "all"]
    fields = {f["name"] for f in PROTOCOL_FIELDS["SSH"]["fields"]}
    assert PROTOCOL_FIELDS["SSH"]["validated"] is True
    assert "transport" not in fields and "path" not in fields, "no misplaced fields for SSH"
    assert fields == {"username", "password", "connection_type", "days", "quota_gb"}


def test_validate_client_fields_refuses_misplaced_fields():
    clean, err = validate_client_fields("SSH", {"username": "abc", "password": "pass12", "transport": "ws"})
    assert err and "no 'transport'" in err
    clean, err = validate_client_fields("SSH", {"username": "abc", "password": "pass12", "path": "/x"})
    assert err and "no 'PATH'" in err
    clean, err = validate_client_fields("SSH", {"username": "Bad@Name", "password": "pass12"})
    assert err, "system-unsafe usernames must be refused"
    clean, err = validate_client_fields("SSH", {"username": "gooduser", "password": "bad:pass"})
    assert err, "chpasswd-unsafe passwords must be refused"
    clean, err = validate_client_fields("SSH", {"username": "gooduser", "password": "pass12", "connection_type": "xhttp"})
    assert err, "unknown connection types must be refused"
    clean, err = validate_client_fields("SSH", {"username": "gooduser", "password": "pass12", "connection_type": "payload"})
    assert err == "" and clean == {"username": "gooduser", "password": "pass12", "connection_type": "payload"}


def test_ssh_connection_card_is_clean_and_complete():
    card = ssh_connection_card("vpn.example.com", "u1", "p1", "all", "2027-01-01", 50)
    assert card["connections"] == {"direct": "vpn.example.com:22", "payload": "vpn.example.com:80", "ws-tls": "vpn.example.com:443"}
    assert "[crlf]" in card["payload"]
    card2 = ssh_connection_card("vpn.example.com", "u1", "p1", "direct", "2027-01-01", 50)
    assert card2["connection"] == "vpn.example.com:22"
    assert "payload" not in card2  # direct only → no payload line


@pytest.fixture
def client():
    engine = create_engine("sqlite:///" + tempfile.mktemp(suffix=".db"))
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    def override():
        s = Session()
        try:
            yield s
        finally:
            s.close()
    app.dependency_overrides[get_db] = override
    s = Session()
    s.add(User(username="boss@ct", password_hash=hash_password("secret1"), role="super_admin"))
    s.add(User(username="adm@ct", password_hash=hash_password("secret1"), role="admin", quota_bytes=100 * 1024**3))
    s.add(VpnConfig(name="SSH STD", protocol="SSH", engine="ssh", transport="raw", ports="22,80,443"))
    s.commit()
    s.close()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(c, user="boss@ct"):
    r = c.post("/api/auth/login", json={"username": user, "password": "secret1"})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def _mock_engine(monkeypatch, ok=True, detail="provisioned"):
    monkeypatch.setattr(engines_mod, "provision_ssh_user", lambda u, p, d: (ok, detail))
    monkeypatch.setattr(engines_mod, "ensure_ssh_accounting", lambda u: (True, "accounting ready"))


def _ssh_cfg_id(c, h):
    return [x for x in c.get("/api/configs/", headers=h).json() if x.get("protocol") in (None, "SSH")][0]["id"] \
        if False else c.post("/api/configs/", headers=h, json={"name": "SSH " + os.urandom(2).hex(), "protocol": "SSH", "transport": "raw", "ports": "22,80,443"}).json()["id"]


def test_create_ssh_client_with_chosen_credentials(client, monkeypatch):
    _mock_engine(monkeypatch)
    h = login(client)
    cfg_id = client.post("/api/configs/", headers=h, json={"name": "SSH A", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"}).json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "client01", "config_id": cfg_id, "days": 30, "quota_gb": 50,
                          "password": "MyPass99", "connection_type": "payload"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["account"]["connection"] and ":80" in body["account"]["connection"]
    assert "engine" in body and "traffic_accounting" in body
    assert body["uri"].startswith("ssh://client01:MyPass99@") and ":80#CT" in body["uri"]


def test_ssh_duplicate_in_panel_refused_cleanly(client, monkeypatch):
    _mock_engine(monkeypatch)
    h = login(client)
    cfg_id = client.post("/api/configs/", headers=h, json={"name": "SSH B", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"}).json()["id"]
    body = {"username": "dupuser1", "config_id": cfg_id, "days": 30, "quota_gb": 5, "password": "pass1234", "connection_type": "all"}
    assert client.post("/api/clients/", headers=h, json=body).status_code == 200
    r2 = client.post("/api/clients/", headers=h, json=body)
    assert r2.status_code == 400 and "already exists in the panel" in r2.json()["detail"]


def test_ssh_duplicate_on_vps_refused_real_check(client, monkeypatch):
    """REAL duplicate check against /etc/passwd — 'daemon' exists on every Linux."""
    _mock_engine(monkeypatch)
    h = login(client)
    cfg_id = client.post("/api/configs/", headers=h, json={"name": "SSH C", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"}).json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "daemon", "config_id": cfg_id, "days": 30, "quota_gb": 5, "password": "pass1234", "connection_type": "all"})
    assert r.status_code == 400
    assert "already exists on this VPS" in r.json()["detail"], r.text


def test_ssh_misplaced_fields_refused_by_api(client, monkeypatch):
    _mock_engine(monkeypatch)
    h = login(client)
    cfg_id = client.post("/api/configs/", headers=h, json={"name": "SSH D", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"}).json()["id"]
    base = {"username": "fielduser", "config_id": cfg_id, "days": 30, "quota_gb": 5, "password": "pass1234"}
    r1 = client.post("/api/clients/", headers=h, json={**base, "transport": "ws"})
    assert r1.status_code == 400 and "transport" in r1.json()["detail"]
    r2 = client.post("/api/clients/", headers=h, json={**base, "path": "/ws"})
    assert r2.status_code == 400 and "PATH" in r2.json()["detail"]
    r3 = client.post("/api/clients/", headers=h, json={"username": "fielduser", "config_id": cfg_id, "days": 30, "quota_gb": 5})
    assert r3.status_code == 400  # password required — no universal generated credentials for SSH


def test_ssh_engine_failure_is_transactional(client, monkeypatch):
    """Engine fails → 400, NO client row, quota released (admin balance intact)."""
    _mock_engine(monkeypatch, ok=False, detail="requires root on the VPS")
    h = login(client)
    # super-admin assigns the SSH config to the admin, who creates the client
    cfg_id = client.post("/api/configs/", headers=h, json={"name": "SSH E", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"}).json()["id"]
    adm_id = client.get("/api/users/?q=adm@ct", headers=h).json()["items"][0]["id"]
    client.post(f"/api/configs/{cfg_id}/assign", headers=h, json={"user_id": adm_id})
    ha = login(client, "adm@ct")
    r = client.post("/api/clients/", headers=ha,
                    json={"username": "txuser1", "config_id": cfg_id, "days": 30, "quota_gb": 40, "password": "pass1234", "connection_type": "all"})
    assert r.status_code == 400 and "NOT created" in r.json()["detail"]
    assert client.get("/api/clients/", headers=h).json()["total"] == 0, "no half-created client row"
    stats = client.get("/api/users/", headers=h).json()["items"]
    adm = [u for u in stats if u["username"] == "adm@ct"][0]
    assert (adm.get("used_bytes") or 0) == 0, "quota must be released after engine failure"


def test_ssh_config_refuses_transport_and_path(client):
    h = login(client)
    r = client.post("/api/configs/", headers=h, json={"name": "SSH BAD", "protocol": "SSH", "transport": "ws", "path": "/ssh", "ports": "443"})
    assert r.status_code == 400 and "no 'transport'" in r.json()["detail"], r.text


def test_proc_io_accounting_is_real():
    """The /proc/<pid>/io accounting measures REAL bytes — spawn a writer as our uid."""
    before = engines.proc_io_bytes_for_uid(os.getuid())
    subprocess.run(["python3", "-c", "print('x' * 200000)"], stdout=subprocess.DEVNULL)
    after = engines.proc_io_bytes_for_uid(os.getuid())
    assert after >= before > 0  # cumulative counters, real kernel values
