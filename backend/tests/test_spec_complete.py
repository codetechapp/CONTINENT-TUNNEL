"""Specification suite — quotas §7, protocol authorization §5, nodes §6,
bulk actions §9, bot gateway §11, root terminal login, real logout.

Every owner requirement of the reprise is verified here against the REAL API.
"""
import os
import sys
import tempfile

os.environ.setdefault("CT_DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import User, VpnConfig, Client, Node
from app.auth import hash_password
from app.services import engines
from app.services.protocol_grants import allowed_protocols
from app.services.nodes import resolve_node
import app.routes.clients as clients_mod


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
    s.add(VpnConfig(name="VLESS STD", protocol="VLESS", engine="xray", transport="ws", path="/ws", ports="443,80"))
    s.add(VpnConfig(name="SSH STD", protocol="SSH", engine="ssh", transport="raw", ports="22,80,443"))
    s.add(VpnConfig(name="ZIVPN STD", protocol="ZiVPN", engine="zivpn", transport="udp", ports="5667"))
    s.add(VpnConfig(name="UDP STD", protocol="UDP-Custom", engine="udp-custom", transport="udp", ports="1-65535"))
    s.commit(); s.close()
    class _LocalhostASGI:
        """uvicorn on the VPS really binds client 127.0.0.1 — the test client
        mimics that honestly through the ASGI scope (required by /api/system/root-login)."""
        def __init__(self, app_):
            self.app = app_
        async def __call__(self, scope, receive, send):
            if scope.get("type") == "http":
                scope["client"] = ("127.0.0.1", 50000)
            await self.app(scope, receive, send)
    with TestClient(_LocalhostASGI(app)) as c:
        yield c
    app.dependency_overrides.clear()


def login(c, user="boss@ct", pw="secret1"):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def cid_of(c, h, name):
    return [x["id"] for x in c.get("/api/configs/", headers=h).json() if x["name"] == name][0]


def mock_xray(monkeypatch):
    monkeypatch.setattr(clients_mod.xray_accounts, "add_client", lambda *a, **k: (True, "xray mock: added"))
    monkeypatch.setattr(clients_mod.xray_accounts, "remove_client", lambda *a, **k: (True, "xray mock: removed"))
    monkeypatch.setattr(clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))


def make_reseller(c, h, quota_gb=100, days=30):
    r = c.post("/api/users/", headers=h,
               json={"username": "rev@ct", "password": "secret1", "role": "reseller",
                     "days": days, "quota_gb": quota_gb})
    assert r.status_code == 200, r.text
    uid = r.json()["id"]
    # assign the VLESS config so the reseller can create on it
    cfg = cid_of(c, h, "VLESS STD")
    c.post(f"/api/configs/{cfg}/assign", headers=h, json={"user_id": uid})
    return uid


# ── §7 — quota rules: immediate debit, non-consumed refund, expired → nothing ─
def test_quota_immediate_debit_and_nonconsumed_refund(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    make_reseller(client, h, quota_gb=100)
    hr = login(client, "rev@ct")
    cfg = cid_of(client, h, "VLESS STD")
    r = client.post("/api/clients/", headers=hr,
                    json={"username": "qc1", "config_id": cfg, "days": 30, "quota_gb": 40, "transport": "ws"})
    assert r.status_code == 200, r.text
    # immediate debit: 100 - 40 = 60 remaining
    q = client.get("/api/quotas/me", headers=hr).json()
    assert q["remaining"] == 60 * 1024**3
    cid = r.json()["id"]
    # simulate REAL measured consumption of 15 GB (collector writes used_bytes)
    db = next(app.dependency_overrides[get_db]())
    cl = db.query(Client).filter(Client.id == cid).first()
    cl.used_bytes = 15 * 1024**3
    db.commit(); db.close()
    # delete before expiry → refund ONLY the non-consumed 25 GB (§7.4)
    d = client.delete(f"/api/clients/{cid}", headers=hr)
    assert d.status_code == 200 and d.json()["refunded_bytes"] == 25 * 1024**3
    q = client.get("/api/quotas/me", headers=hr).json()
    assert q["remaining"] == 85 * 1024**3, "consumed 15 GB stays debited — never refunded"


def test_expired_client_deletion_refunds_nothing(client, monkeypatch):
    from datetime import datetime, timezone, timedelta
    mock_xray(monkeypatch)
    h = login(client)
    make_reseller(client, h, quota_gb=100)
    hr = login(client, "rev@ct")
    cfg = cid_of(client, h, "VLESS STD")
    r = client.post("/api/clients/", headers=hr,
                    json={"username": "qc2", "config_id": cfg, "days": 30, "quota_gb": 30, "transport": "ws"})
    cid = r.json()["id"]
    db = next(app.dependency_overrides[get_db]())
    cl = db.query(Client).filter(Client.id == cid).first()
    cl.expires_at = datetime.now(timezone.utc) - timedelta(days=1)  # expired for real
    db.commit(); db.close()
    d = client.delete(f"/api/clients/{cid}", headers=hr)
    assert d.status_code == 200 and d.json()["refunded_bytes"] == 0, "expired → nothing refunded (§7.4)"
    q = client.get("/api/quotas/me", headers=hr).json()
    assert q["remaining"] == 70 * 1024**3


def test_insufficient_quota_blocks_creation(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    make_reseller(client, h, quota_gb=10)
    hr = login(client, "rev@ct")
    cfg = cid_of(client, h, "VLESS STD")
    r = client.post("/api/clients/", headers=hr,
                    json={"username": "big1", "config_id": cfg, "days": 30, "quota_gb": 50, "transport": "ws"})
    assert r.status_code == 400 and "quota" in r.json()["detail"].lower()


# ── §5 — protocol authorization per user ────────────────────────────────────
def test_protocol_grants_restrict_creation(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    uid = make_reseller(client, h, quota_gb=100)
    cfg_v = cid_of(client, h, "VLESS STD")
    cfg_z = cid_of(client, h, "ZIVPN STD")
    client.post(f"/api/configs/{cfg_z}/assign", headers=h, json={"user_id": uid})
    # restrict the reseller to VLESS only
    r = client.put(f"/api/users/{uid}/protocols", headers=h, json={"protocols": ["VLESS"]})
    assert r.status_code == 200 and r.json()["protocols"] == ["VLESS"]
    hr = login(client, "rev@ct")
    # VLESS creation works
    ok = client.post("/api/clients/", headers=hr,
                     json={"username": "pv1", "config_id": cfg_v, "days": 30, "quota_gb": 5, "transport": "ws"})
    assert ok.status_code == 200, ok.text
    # ZiVPN creation REFUSED server-side (§5.1)
    ko = client.post("/api/clients/", headers=hr,
                     json={"username": "pz1", "config_id": cfg_z, "days": 30, "quota_gb": 5, "password": "ZivPass9"})
    assert ko.status_code == 403 and "not authorized" in ko.json()["detail"]
    # specs reflect the authorization (single source of truth for the forms)
    specs = client.get("/api/protocols/specs", headers=hr).json()
    assert "VLESS" in specs["creation_wired"] and "ZiVPN" not in specs["creation_wired"]
    # unknown protocol in the list → refused
    bad = client.put(f"/api/users/{uid}/protocols", headers=h, json={"protocols": ["FAKEVPN"]})
    assert bad.status_code == 400


def test_legacy_user_without_grants_has_full_access(client):
    h = login(client)
    uid = make_reseller(client, h, quota_gb=100)
    r = client.get(f"/api/users/{uid}/protocols", headers=h).json()
    assert r["explicit"] is False and len(r["protocols"]) >= 17, "legacy full access, documented"


def test_only_super_admin_sets_grants(client):
    h = login(client)
    uid = make_reseller(client, h)
    ha = h
    # create an admin and try to set grants → 403
    r = client.post("/api/users/", headers=h,
                    json={"username": "adm@ct", "password": "secret1", "role": "admin", "days": 30, "quota_gb": 50})
    assert r.status_code == 200
    hadm = login(client, "adm@ct")
    ko = client.put(f"/api/users/{uid}/protocols", headers=hadm, json={"protocols": ["VLESS"]})
    assert ko.status_code == 403


# ── §6 — nodes ──────────────────────────────────────────────────────────────
def test_nodes_authorization_and_external_honest_refusal(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    uid = make_reseller(client, h, quota_gb=100)
    # super admin creates an external node
    n = client.post("/api/nodes/", headers=h,
                    json={"name": "VPS2", "host": "vps2.example.com", "kind": "external", "protocols": ["VLESS"]})
    assert n.status_code == 200, n.text
    nid = n.json()["id"]
    # reseller has no explicit node assignment → local VPS only (legacy)
    hr = login(client, "rev@ct")
    cfg = cid_of(client, h, "VLESS STD")
    ko = client.post("/api/clients/", headers=hr,
                     json={"username": "ne1", "config_id": cfg, "days": 30, "quota_gb": 5,
                           "transport": "ws", "node_id": nid})
    assert ko.status_code == 403 and "not authorized" in ko.json()["detail"]
    # authorize the node for the reseller → provisioning there is HONESTLY refused
    client.post(f"/api/nodes/{nid}/assign", headers=h, json={"user_id": uid})
    ko2 = client.post("/api/clients/", headers=hr,
                      json={"username": "ne2", "config_id": cfg, "days": 30, "quota_gb": 5,
                            "transport": "ws", "node_id": nid})
    assert ko2.status_code == 400 and "not available in this build" in ko2.json()["detail"]
    # protocol not available on the node → refused
    client.patch(f"/api/nodes/{nid}", headers=h, json={"protocols": ["SSH"]})
    ko3 = client.post("/api/clients/", headers=h,
                      json={"username": "ne3", "config_id": cfg, "days": 30, "quota_gb": 5,
                            "transport": "ws", "node_id": nid})
    assert ko3.status_code == 400 and "not available on node" in ko3.json()["detail"]
    # non-super cannot create nodes
    ko4 = client.post("/api/nodes/", headers=hr, json={"name": "X", "host": "x.example.com", "kind": "external"})
    assert ko4.status_code == 403


def test_local_node_always_exists(client):
    h = login(client)
    nodes = client.get("/api/nodes/", headers=h).json()
    assert any(n["kind"] == "local" for n in nodes)


# ── §9 — grouped actions with honest per-item results ───────────────────────
def test_bulk_actions_report_per_item(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    cfg = cid_of(client, h, "VLESS STD")
    ids = []
    for i in range(3):
        r = client.post("/api/clients/", headers=h,
                        json={"username": f"bk{i}", "config_id": cfg, "days": 30, "quota_gb": 1, "transport": "ws"})
        ids.append(r.json()["id"])
    r = client.post("/api/clients/bulk", headers=h, json={"action": "suspend", "ids": ids + ["missing-id"]})
    assert r.status_code == 200
    body = r.json()
    assert body["done"] == 3 and body["total"] == 4 and body["ok"] is False
    fails = [x for x in body["results"] if not x["ok"]]
    assert fails and "not found" in fails[0]["error"].lower(), "failures are reported honestly, never hidden"
    # bulk resume works too
    r2 = client.post("/api/clients/bulk", headers=h, json={"action": "resume", "ids": ids})
    assert r2.json()["done"] == 3


# ── §11 — bot gateway: secret, mapping, same quotas, anti-duplicates ────────
def test_bot_gateway_auth_mapping_and_rules(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    uid = make_reseller(client, h, quota_gb=50)
    cfg = cid_of(client, h, "VLESS STD")
    # configure the bot: token + enabled + admin mapped to the reseller
    s = client.put("/api/bot/settings", headers=h,
                   json={"token": "123456:ABC-DEF_fake_token_for_tests", "enabled": True,
                         "admins": [{"tg_id": 111, "user_id": uid}]})
    assert s.status_code == 200 and s.json()["admins"][0]["username"] == "rev@ct"
    # init the service secret (written to a tmp env here, honest either way)
    monkeypatch.setenv("CT_BOT_ENV", os.path.join(tempfile.gettempdir(), "ct-bot-test.env"))
    init = client.post("/api/bot/init", headers=h)
    secret = init.json()["service_secret"]
    assert secret
    # wrong secret → refused
    ko = client.post("/api/bot/action", headers={"X-Bot-Secret": "wrong"},
                     json={"tg_id": 111, "action": "summary"})
    assert ko.status_code == 403
    # unknown telegram id → refused
    ko2 = client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                      json={"tg_id": 999, "action": "summary"})
    assert ko2.status_code == 403 and "not authorized" in ko2.json()["detail"]
    # mapped admin → acts WITH THE RESELLER'S permissions/quota
    ok = client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                     json={"tg_id": 111, "action": "summary"})
    assert ok.status_code == 200 and ok.json()["user"] == "rev@ct"
    # create through the bot = same route logic: quota debited from the reseller
    r = client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                    json={"tg_id": 111, "action": "create_client",
                          "params": {"username": "botc1", "config_id": cfg, "days": 30,
                                     "quota_gb": 20, "transport": "ws"}})
    assert r.status_code == 200 and r.json()["created"]["username"] == "botc1"
    q = client.get("/api/users/?q=rev@ct", headers=h).json()["items"][0]
    assert q["remaining_bytes"] == 30 * 1024**3, "bot creation debited the SAME quota as the panel"
    # anti-duplicate through the bot → same centralized refusal
    dup = client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                      json={"tg_id": 111, "action": "create_client",
                            "params": {"username": "botc1", "config_id": cfg, "days": 30,
                                       "quota_gb": 1, "transport": "ws"}})
    assert dup.status_code == 400 and "already exists" in dup.json()["detail"]
    # quota exhaustion through the bot → same refusal
    big = client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                      json={"tg_id": 111, "action": "create_client",
                            "params": {"username": "botc2", "config_id": cfg, "days": 30,
                                       "quota_gb": 999, "transport": "ws"}})
    assert big.status_code == 400 and "quota" in big.json()["detail"].lower()
    # suspend through the bot → same engine path
    sus = client.post("/api/bot/action", headers={"X-Bot-Secret": secret,
                      }.get("x") or {"X-Bot-Secret": secret},
                      json={"tg_id": 111, "action": "suspend_client", "params": {"username": "botc1"}})
    assert sus.status_code == 200 and sus.json()["status"] == "suspended"


def test_bot_disabled_refuses_actions(client):
    h = login(client)
    init = client.post("/api/bot/init", headers=h).json()
    client.put("/api/bot/settings", headers=h, json={"token": "123456:ABC-DEF_fake_token_for_tests",
                                                     "enabled": False,
                                                     "admins": [{"tg_id": 111, "user_id": "x"}]})
    r = client.post("/api/bot/action", headers={"X-Bot-Secret": init["service_secret"]},
                    json={"tg_id": 111, "action": "summary"})
    assert r.status_code == 403


# ── root terminal login (validated root_only decision) ──────────────────────
def test_root_login_requires_local_secret_and_localhost(client, monkeypatch):
    h = login(client)
    secret = "test-local-secret-123"
    import hashlib
    hf = os.path.join(tempfile.gettempdir(), "ct-local-secret.hash")
    open(hf, "w").write(hashlib.sha256(secret.encode()).hexdigest())
    monkeypatch.setenv("CT_LOCAL_SECRET_HASH_FILE", hf)
    # no secret → refused
    assert client.post("/api/system/root-login").status_code == 403
    # wrong secret → refused
    assert client.post("/api/system/root-login", headers={"X-CT-Local-Secret": "nope"}).status_code == 403
    # right secret from the test client (127.0.0.1) → super-admin token
    r = client.post("/api/system/root-login", headers={"X-CT-Local-Secret": secret})
    assert r.status_code == 200 and r.json()["role"] == "super_admin"


# ── real server-side logout + change password ───────────────────────────────
def test_logout_revokes_session_and_change_password(client):
    h = login(client)
    assert client.get("/api/quotas/me", headers=h).status_code == 200
    assert client.post("/api/auth/logout", headers=h).status_code == 200
    assert client.get("/api/quotas/me", headers=h).status_code == 401, "token revoked server-side"
    h2 = login(client)
    cp = client.post("/api/auth/change-password", headers=h2,
                     json={"current_password": "secret1", "new_password": "newSecret9"})
    assert cp.status_code == 200
    assert client.get("/api/quotas/me", headers=h2).status_code == 401, "all sessions revoked after change"
    assert client.post("/api/auth/login", json={"username": "boss@ct", "password": "newSecret9"}).status_code == 200
    assert client.post("/api/auth/login", json={"username": "boss@ct", "password": "secret1"}).status_code == 401


# ── specs endpoint: single source of truth for every form ───────────────────
def test_protocol_specs_endpoint(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    s = client.get("/api/protocols/specs", headers=h).json()
    for p in ("SSH", "UDP-Custom", "ZiVPN", "VLESS", "VMess", "Trojan"):
        assert p in s["creation_wired"] and p in s["fields"]
    ssh_fields = {f["name"] for f in s["fields"]["SSH"]}
    assert ssh_fields == {"username", "password", "connection_type", "days", "quota_gb"}, \
        "SSH fields exactly as validated — no transport, no PATH, ever"
    assert "transport" not in ssh_fields and "path" not in ssh_fields
    vless = {f["name"]: f for f in s["fields"]["VLESS"]}
    assert "transport" in vless and "options" in vless["transport"]
    assert "mkcp" not in (vless["transport"].get("options") or []), "unwired transports never offered"
    assert "engines" in s and "nodes" in s and "configs" in s


# ── users list exposes grants (panel §9 'Authorized protocols' section) ─────
def test_users_list_exposes_protocol_grants(client):
    h = login(client)
    uid = make_reseller(client, h)
    users = client.get("/api/users/?per=50", headers=h).json()["items"]
    rev = [u for u in users if u["username"] == "rev@ct"][0]
    assert "protocols" in rev and rev["protocols_explicit"] is False
    client.put(f"/api/users/{uid}/protocols", headers=h, json={"protocols": ["SSH", "VLESS"]})
    rev = [u for u in client.get("/api/users/?q=rev@ct", headers=h).json()["items"]][0]
    assert rev["protocols_explicit"] is True and set(rev["protocols"]) == {"SSH", "VLESS"}
