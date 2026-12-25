"""Real API tests: client CRUD, suspend/resume, quota edits, account quota breakdown,
validation errors, credentials audit, banner, role change preservation."""
import os, sys, uuid, tempfile
os.environ["CT_DATABASE_URL"] = "sqlite:///" + tempfile.mktemp(suffix=".db")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from datetime import datetime, timezone, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import User, Client, VpnConfig
from app.auth import hash_password

import pytest as _pytest
import app.routes.clients as _clients_mod

@_pytest.fixture(autouse=True)
def _xray_engine_mocked(monkeypatch):
    """These tests exercise lifecycle/quota/audit, not the engine boundary —
    the Xray engine itself is tested for REAL in test_xray_validated.py."""
    monkeypatch.setattr(_clients_mod.xray_accounts, "add_client", lambda *a, **k: (True, "xray engine (mocked): account added"))
    monkeypatch.setattr(_clients_mod.xray_accounts, "remove_client", lambda *a, **k: (True, "xray engine (mocked): removed"))
    monkeypatch.setattr(_clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))


@pytest.fixture
def client():
    engine = create_engine("sqlite:///" + tempfile.mktemp(suffix=".db"))
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    def override():
        s = Session()
        try: yield s
        finally: s.close()
    app.dependency_overrides[get_db] = override
    s = Session()
    # Seed: super admin, admin with quota, reseller, config
    sa = User(username="boss@ct", password_hash=hash_password("secret1"), role="super_admin")
    s.add(sa)
    adm = User(username="adm@ct", password_hash=hash_password("secret1"), role="admin",
               parent_id=None, quota_bytes=100 * 1024**3)
    s.add(adm)
    cfg = VpnConfig(name="ORANGE PREMIUM", protocol="VLESS", engine="xray", transport="ws", path="/ws", ports="443")
    s.add(cfg)
    s.commit()
    s.close()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()

def login(c, user="boss@ct", pw="secret1"):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}

# ---- Client lifecycle ----
def test_client_full_lifecycle(client):
    h = login(client)
    # create
    cfgs = client.get("/api/configs/", headers=h).json()
    cfg_id = cfgs[0]["id"]
    r = client.post("/api/clients/", headers=h, json={"username": "c1@x", "config_id": cfg_id, "days": 30, "quota_gb": 10})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    # list
    lst = client.get("/api/clients/", headers=h).json()
    assert lst["total"] == 1
    item = lst["items"][0]
    # card fields present
    for k in ("username","status","config","quota_bytes","used_bytes","remaining_bytes","expires_at"):
        assert k in item
    # suspend
    assert client.post(f"/api/clients/{cid}/suspend", headers=h).json()["status"] == "suspended"
    # resume
    assert client.post(f"/api/clients/{cid}/resume", headers=h).json()["status"] == "active"
    # quota edit
    r = client.patch(f"/api/clients/{cid}/quota", headers=h, json={"quota_gb": 20})
    assert r.status_code == 200 and r.json()["quota_bytes"] == 20 * 1024**3
    # credentials (audit-logged)
    r = client.get(f"/api/clients/{cid}/credentials", headers=h)
    assert r.status_code == 200
    assert "uuid" in r.json()["credentials"]
    # delete
    assert client.delete(f"/api/clients/{cid}", headers=h).json()["ok"]
    assert client.get("/api/clients/", headers=h).json()["total"] == 0

def test_invalid_inputs_rejected(client):
    h = login(client)
    cfg_id = client.get("/api/configs/", headers=h).json()[0]["id"]
    # owner-validated logic: client usernames are PLAIN (v1 style) — no @ required,
    # but genuinely invalid usernames are still refused server-side
    r = client.post("/api/clients/", headers=h, json={"username": "x", "config_id": cfg_id, "days": 30, "quota_gb": 1})
    assert r.status_code == 400  # too short
    r = client.post("/api/clients/", headers=h, json={"username": "<script>", "config_id": cfg_id, "days": 30, "quota_gb": 1})
    assert r.status_code == 400  # invalid characters
    # negative days
    r = client.post("/api/clients/", headers=h, json={"username": "ok@x", "config_id": cfg_id, "days": -5, "quota_gb": 1})
    assert r.status_code == 400
    # config attribution is ENFORCED server-side (owner rule 2026-12-26):
    h2 = login(client, "adm@ct", "secret1")
    r = client.post("/api/clients/", headers=h2, json={"username": "adm@x", "config_id": cfg_id, "days": 31, "quota_gb": 1})
    assert r.status_code == 403, "admin has no assignment on this config"
    adm_id = client.get("/api/users/?q=adm@ct", headers=h).json()["items"][0]["id"]
    client.post(f"/api/configs/{cfg_id}/assign", headers=h, json={"user_id": adm_id})
    # 31 days is refused for EVERY role now (7-30 days rule, no bypass):
    r = client.post("/api/clients/", headers=h2, json={"username": "adm@x", "config_id": cfg_id, "days": 31, "quota_gb": 1})
    assert r.status_code == 400
    # huge quota refused
    r = client.post("/api/clients/", headers=h, json={"username": "q@x", "config_id": cfg_id, "days": 30, "quota_gb": 99999999})
    assert r.status_code == 400
    # invalid port in config
    r = client.post("/api/configs/", headers=h, json={"name": "BAD", "protocol": "VLESS", "transport": "ws", "path": "/x", "ports": "99999"})
    assert r.status_code == 400

# ---- Account quota breakdown (Accès et comptes) ----
def test_account_quota_breakdown(client):
    h = login(client)
    # create reseller with 50GB quota
    r = client.post("/api/users/", headers=h, json={"username": "rev@ct", "password": "secret1", "role": "reseller", "days": 30, "quota_gb": 50})
    assert r.status_code == 200, r.text
    rev_id = r.json()["id"]
    # login as reseller, create client 20GB (config assigned first — enforced)
    hr = login(client, "rev@ct", "secret1")
    cfg_id = client.get("/api/configs/", headers=login(client)).json()[0]["id"]
    client.post(f"/api/configs/{cfg_id}/assign", headers=h, json={"user_id": rev_id})
    r = client.post("/api/clients/", headers=hr, json={"username": "rc@x", "config_id": cfg_id, "days": 30, "quota_gb": 20})
    assert r.status_code == 200, r.text
    # super admin views grouped breakdown
    r = client.get("/api/users/?group=creator", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert "groups" in data
    flat = [m for g in data["groups"] for m in g["members"]]
    rev = next(m for m in flat if m["username"] == "rev@ct")
    assert rev["attributed_bytes"] == 50 * 1024**3
    assert rev["distributed_clients_bytes"] == 20 * 1024**3
    assert rev["remaining_bytes"] == 30 * 1024**3
    assert rev["client_count"] == 1
    # groups labeled by creator
    labels = [g["label"] for g in data["groups"]]
    assert any("super-admin" in l or "boss" in l for l in labels)

# ---- Hierarchy: admin can't create admin; reseller can't create reseller ----
def test_role_rules(client):
    h = login(client)
    # super creates admin
    assert client.post("/api/users/", headers=h, json={"username": "a2@ct", "password": "secret1", "role": "admin", "days": 30}).status_code == 200
    # admin tries to create admin → 403
    ha = login(client, "adm@ct", "secret1")
    r = client.post("/api/users/", headers=ha, json={"username": "a3@ct", "password": "secret1", "role": "admin", "days": 30})
    assert r.status_code == 403
    # admin creates reseller → 200
    r = client.post("/api/users/", headers=ha, json={"username": "r2@ct", "password": "secret1", "role": "reseller", "days": 30, "quota_gb": 10})
    assert r.status_code == 200
    # that reseller (no can_create_sub) tries sub_reseller → 403
    hr = login(client, "r2@ct", "secret1")
    r = client.post("/api/users/", headers=hr, json={"username": "s2@ct", "password": "secret1", "role": "sub_reseller", "days": 30})
    assert r.status_code == 403
    # non-super cannot grant can_create_sub (silently false)
    r = client.post("/api/users/", headers=ha, json={"username": "r3@ct", "password": "secret1", "role": "reseller", "days": 30, "quota_gb": 10, "can_create_sub": True})
    assert r.status_code == 200 and r.json()["can_create_sub"] is False

# ---- Role change preserves clients ----
def test_role_change_preserves_data(client):
    h = login(client)
    # admin creates a client
    ha = login(client, "adm@ct", "secret1")
    cfg_id = client.get("/api/configs/", headers=h).json()[0]["id"]
    adm_id0 = client.get("/api/users/?q=adm@ct", headers=h).json()["items"][0]["id"]
    client.post(f"/api/configs/{cfg_id}/assign", headers=h, json={"user_id": adm_id0})
    r = client.post("/api/clients/", headers=ha, json={"username": "keep@x", "config_id": cfg_id, "days": 30, "quota_gb": 5})
    cid = r.json()["id"]
    adm_id = client.get("/api/users/?q=adm@ct", headers=h).json()["items"][0]["id"]
    # super changes admin → reseller
    r = client.patch(f"/api/users/{adm_id}", headers=h, json={"role": "reseller"})
    assert r.status_code == 200
    # client still exists, same creator
    c2 = client.get(f"/api/clients/{cid}", headers=h)
    assert c2.status_code == 200
    assert c2.json()["username"] == "keep@x"

# ---- Super admin total control ----
def test_super_admin_controls(client):
    h = login(client)
    adm_id = client.get("/api/users/?q=adm@ct", headers=h).json()["items"][0]["id"]
    # reset password → temp returned once
    r = client.post(f"/api/users/{adm_id}/reset-password", headers=h, json={})
    assert r.status_code == 200 and len(r.json()["temporary_password"]) >= 6
    # new password works
    login(client, "adm@ct", r.json()["temporary_password"])
    # suspend panel access
    assert client.patch(f"/api/users/{adm_id}", headers=h, json={"status": "suspended"}).status_code == 200
    # suspended cannot login
    assert client.post("/api/auth/login", json={"username": "adm@ct", "password": r.json()["temporary_password"]}).status_code in (401, 403)
    # reactivate
    client.patch(f"/api/users/{adm_id}", headers=h, json={"status": "active"})
    # give admin a child, then delete must be refused (orphan protection)
    client.post("/api/users/", headers=h, json={"username": "childof@ct", "password": "secret1", "role": "reseller", "days": 30})
    # find that reseller and re-parent? Simpler: admin creates a reseller
    client.post("/api/users/", headers=login(client, "adm@ct", r.json()["temporary_password"]),
                json={"username": "under_adm@ct", "password": "secret1", "role": "reseller", "days": 30, "quota_gb": 10})
    r = client.delete(f"/api/users/{adm_id}", headers=h)
    assert r.status_code == 400  # has children → refused with message

# ---- Branch isolation ----
def test_branch_isolation_api(client):
    h = login(client)
    # super creates two admins
    client.post("/api/users/", headers=h, json={"username": "A1@ct", "password": "secret1", "role": "admin", "days": 30})
    client.post("/api/users/", headers=h, json={"username": "A2@ct", "password": "secret1", "role": "admin", "days": 30})
    h1 = login(client, "A1@ct", "secret1")
    users = client.get("/api/users/", headers=h1).json()["items"]
    names = [u["username"] for u in users]
    assert "A1@ct" in names and "A2@ct" not in names  # sees own branch only

# ---- Banner (real usage) ----
def test_banner_usage(client):
    h = login(client)
    cfg_id = client.get("/api/configs/", headers=h).json()[0]["id"]
    client.post("/api/clients/", headers=h, json={"username": "b1@x", "config_id": cfg_id, "days": 30, "quota_gb": 30})
    r = client.get("/api/banner?user=b1@x")
    assert r.status_code == 200
    text = r.text
    assert "b1@x" in text and "0" in text and "30" in text  # "0 MB / 30 GB"-style
    # unknown user → generic welcome, no leak
    r2 = client.get("/api/banner?user=ghost@x")
    assert r2.status_code == 200 and "Usage" not in r2.text

# ---- Audit log ----
def test_audit_log_records(client):
    h = login(client)
    cfg_id = client.get("/api/configs/", headers=h).json()[0]["id"]
    r = client.post("/api/clients/", headers=h, json={"username": "au@x", "config_id": cfg_id, "days": 30, "quota_gb": 1})
    cid = r.json()["id"]
    client.get(f"/api/clients/{cid}/credentials", headers=h)
    audit = client.get("/api/audit/", headers=h).json()
    actions = [a["action"] for a in audit["items"]]
    assert "client.create" in actions and "client.credentials.view" in actions
    # non-super cannot read audit
    ha = login(client, "adm@ct", "secret1")
    assert client.get("/api/audit/", headers=ha).status_code == 403

# ---- Config confidentiality ----
def test_config_confidentiality(client):
    h = login(client)
    # create reseller + assign nothing → sees empty list (no protocol leak)
    client.post("/api/users/", headers=h, json={"username": "cc@ct", "password": "secret1", "role": "reseller", "days": 30, "quota_gb": 10})
    hr = login(client, "cc@ct", "secret1")
    lst = client.get("/api/configs/", headers=hr).json()
    # either empty or only {id,name} — never protocol/path
    for c in lst:
        assert set(c.keys()) <= {"id", "name"}

# ---- SSH (owner-validated logic 2026-12-25): chosen credentials, per-type ports, NO path ----
def test_ssh_credentials_returned_directly(client, monkeypatch):
    import app.services.engines as eng
    monkeypatch.setattr(eng, "provision_ssh_user", lambda u, p, d: (True, f"SSH system user {u} provisioned"))
    monkeypatch.setattr(eng, "ensure_ssh_accounting", lambda u: (True, "accounting ready"))
    h = login(client)
    r = client.post("/api/configs/", headers=h,
                    json={"name": "SSH PREMIUM", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"})
    assert r.status_code == 200, r.text
    cfg_id = r.json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "sshc1", "config_id": cfg_id, "days": 30, "quota_gb": 10,
                          "password": "pass1234", "connection_type": "ws-tls"})
    assert r.status_code == 200, r.text
    assert r.json()["uri"].startswith("ssh://sshc1:pass1234@") and ":443#CT" in r.json()["uri"]
    cid = r.json()["id"]
    r = client.get(f"/api/clients/{cid}/credentials", headers=h)
    assert r.status_code == 200
    creds = r.json()["credentials"]
    assert creds["username"] == "sshc1" and creds["password"] == "pass1234"
    assert creds["port_direct"] == 22
    assert creds["port_payload"] == 80
    assert creds["port_ws_tls"] == 443
    assert "ws_path" not in creds and "path" not in creds  # SSH has NO path — validated logic
