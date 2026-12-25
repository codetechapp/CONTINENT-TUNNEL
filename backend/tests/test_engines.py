"""Real engine wiring tests: SSH clients must be backed by real system-user calls
(useradd/chpasswd/usermod/userdel) — never simulated, failures surfaced explicitly."""
import app.services.engines as engines_mod
from app.services import engines

import pytest as _pytest
import app.routes.clients as _clients_mod

@_pytest.fixture(autouse=True)
def _xray_engine_mocked(monkeypatch):
    """These tests exercise lifecycle/quota/audit, not the engine boundary —
    the Xray engine itself is tested for REAL in test_xray_validated.py."""
    monkeypatch.setattr(_clients_mod.xray_accounts, "add_client", lambda *a, **k: (True, "xray engine (mocked): account added"))
    monkeypatch.setattr(_clients_mod.xray_accounts, "remove_client", lambda *a, **k: (True, "xray engine (mocked): removed"))
    monkeypatch.setattr(_clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))



def _fake_root(monkey_calls):
    """Stateful fake: useradd makes the user exist, userdel removes it — real lifecycle."""
    created = set()
    def avail():
        return True, ""
    def run(args, input_text=None):
        monkey_calls.append((tuple(args), input_text))
        if tuple(args[:1]) == ("id",):
            return (args[-1] in created), ""
        if tuple(args[:1]) == ("useradd",):
            created.add(args[-1])
            return True, ""
        if tuple(args[:1]) == ("userdel",):
            created.discard(args[-1])
            return True, ""
        return True, ""
    return avail, run


def test_ssh_client_provisions_system_user(client, monkeypatch):
    calls = []
    avail, run = _fake_root(calls)
    monkeypatch.setattr(engines_mod, "_root_engine_available", avail)
    monkeypatch.setattr(engines_mod, "_run", run)
    monkeypatch.setattr(engines_mod, "ssh_system_user_exists", lambda u: False)
    monkeypatch.setattr(engines_mod, "ensure_ssh_accounting", lambda u: (True, "accounting ready"))

    h = login(client)
    r = client.post("/api/configs/", headers=h,
                    json={"name": "SSH ENG", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"})
    cfg_id = r.json()["id"]
    # validated logic: the CREATOR chooses username + password + connection type
    r = client.post("/api/clients/", headers=h,
                    json={"username": "engc1", "config_id": cfg_id, "days": 30, "quota_gb": 5,
                          "password": "EngPass123", "connection_type": "all"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "engine" in body and "provisioned" in body["engine"], body
    # useradd + chpasswd really invoked with the CHOSEN SSH username
    assert any(c[0][:1] == ("useradd",) for c in calls), calls
    assert any(c[0] == ("chpasswd",) and c[1] == "engc1:EngPass123\n" for c in calls), calls
    ssh_user = [c for c in calls if c[0][:1] == ("useradd",)][0][0][-1]
    assert ssh_user == "engc1"  # the chosen username IS the system user


def test_ssh_client_lifecycle_calls_engine(client, monkeypatch):
    calls = []
    avail, run = _fake_root(calls)
    monkeypatch.setattr(engines_mod, "_root_engine_available", avail)
    monkeypatch.setattr(engines_mod, "_run", run)
    monkeypatch.setattr(engines_mod, "ssh_system_user_exists", lambda u: False)
    monkeypatch.setattr(engines_mod, "ensure_ssh_accounting", lambda u: (True, "accounting ready"))

    h = login(client)
    r = client.post("/api/configs/", headers=h,
                    json={"name": "SSH LIFE", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"})
    cfg_id = r.json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "lifec1", "config_id": cfg_id, "days": 30, "quota_gb": 5,
                          "password": "LifePass123", "connection_type": "direct"})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    calls.clear()
    r = client.post(f"/api/clients/{cid}/suspend", headers=h)
    assert r.status_code == 200 and "engine" in r.json() and "locked" in r.json()["engine"]
    assert any(c[0][:2] == ("usermod", "-L") for c in calls), calls
    calls.clear()
    r = client.post(f"/api/clients/{cid}/resume", headers=h)
    assert r.status_code == 200 and "unlocked" in r.json()["engine"]
    assert any(c[0][:2] == ("usermod", "-U") for c in calls), calls
    calls.clear()
    r = client.post(f"/api/clients/{cid}/renew?days=30", headers=h)
    assert r.status_code == 200 and "expiry set" in r.json()["engine"]
    assert any(c[0][:2] == ("usermod", "-e") for c in calls), calls
    calls.clear()
    r = client.delete(f"/api/clients/{cid}", headers=h)
    assert r.status_code == 200 and "removed" in r.json()["engine"]
    assert any(c[0][:1] == ("userdel",) for c in calls), calls


def test_vless_client_never_touches_system_users(client, monkeypatch):
    calls = []
    avail, run = _fake_root(calls)
    monkeypatch.setattr(engines_mod, "_root_engine_available", avail)
    monkeypatch.setattr(engines_mod, "_run", run)
    h = login(client)
    cfg_id = client.get("/api/configs/", headers=h).json()[0]["id"]  # VLESS seed config
    r = client.post("/api/clients/", headers=h,
                    json={"username": "vlessn@ct", "config_id": cfg_id, "days": 30, "quota_gb": 5,
                          "transport": "ws"})
    assert r.status_code == 200, r.text
    assert not any(c[0][:1] == ("useradd",) for c in calls), "xray protocols never touch system users"
    assert "xray" in r.json()["engine"]
    assert not any(c[0][:1] in (("useradd",), ("userdel",)) for c in calls)


def test_engine_failure_is_reported_not_faked(client, monkeypatch):
    """Validated logic: engine failure → explicit 400, nothing half-created."""
    def avail():
        return False, "requires root on the VPS"
    monkeypatch.setattr(engines_mod, "_root_engine_available", avail)
    h = login(client)
    r = client.post("/api/configs/", headers=h,
                    json={"name": "SSH WARN", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"})
    cfg_id = r.json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "warnc1", "config_id": cfg_id, "days": 30, "quota_gb": 5,
                          "password": "WarnPass1", "connection_type": "all"})
    assert r.status_code == 400
    assert "requires root" in r.json()["detail"] and "NOT created" in r.json()["detail"]


def test_settings_env_vars_are_honored(monkeypatch):
    import importlib, os
    monkeypatch.setenv("CT_DATABASE_URL", "sqlite:///./envtest.db")
    monkeypatch.setenv("CT_JWT_SECRET", "unit-test-secret-abc")
    monkeypatch.setenv("CT_PANEL_DOMAIN", "vpn.example.com")
    from app import config as cfg_mod
    cfg_mod.get_settings.cache_clear()
    s = cfg_mod.get_settings()
    assert s.database_url == "sqlite:///./envtest.db"
    assert s.jwt_secret == "unit-test-secret-abc"
    assert s.panel_domain == "vpn.example.com"
    cfg_mod.get_settings.cache_clear()


def test_uri_uses_configured_panel_domain(client, monkeypatch):
    monkeypatch.setenv("CT_PANEL_DOMAIN", "vpn.mondomaine.cm")
    from app import config as cfg_mod
    cfg_mod.get_settings.cache_clear()
    monkeypatch.setattr(engines_mod, "provision_ssh_user", lambda u, p, d: (True, "provisioned"))
    monkeypatch.setattr(engines_mod, "ssh_system_user_exists", lambda u: False)
    monkeypatch.setattr(engines_mod, "ensure_ssh_accounting", lambda u: (True, "accounting ready"))
    h = login(client)
    r = client.post("/api/configs/", headers=h,
                    json={"name": "SSH DOM", "protocol": "SSH", "transport": "raw", "ports": "22,80,443"})
    cfg_id = r.json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "domc1", "config_id": cfg_id, "days": 30, "quota_gb": 5,
                          "password": "DomPass12", "connection_type": "all"})
    assert r.status_code == 200, r.text
    assert "vpn.mondomaine.cm" in r.json()["uri"], r.json()["uri"]
    cfg_mod.get_settings.cache_clear()


def login(c, user="boss@ct", pw="secret1"):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}
