"""Integration regressions for configuration-owned PATH and bot first start."""
import os


def _login(client, username="boss@ct", password="secret1"):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def _action(client, secret, tg_id, action, params=None):
    return client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                       json={"tg_id": tg_id, "action": action, "params": params or {}})


def test_specs_return_configuration_path_for_read_only_form(client):
    h = _login(client)
    r = client.get("/api/protocols/specs", headers=h)
    assert r.status_code == 200, r.text
    cfg = next(c for c in r.json()["configs"] if c["name"] == "ORANGE PREMIUM")
    assert cfg["path"] == "/ws"
    assert cfg["transport"] == "ws"
    assert cfg["ports"] == "443"


def test_grpc_client_does_not_inherit_ws_configuration_path(client, monkeypatch):
    from app.services import endpoints, xray_accounts
    h = _login(client)
    r = client.post("/api/configs/", headers=h, json={
        "name": "GRPC NO PATH", "protocol": "VLESS", "transport": "grpc",
        "path": "/ws", "ports": "443",
    })
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    calls = {}
    monkeypatch.setattr(xray_accounts, "reality_available", lambda *a, **k: (False, None))
    monkeypatch.setattr(xray_accounts, "add_client",
                        lambda *a, **k: calls.update(k) or (True, "mock"))
    monkeypatch.setattr(endpoints, "ensure_endpoint",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("gRPC must not provision a ws PATH")))
    r = client.post("/api/clients/", headers=h, json={
        "username": "grpc@ct", "config_id": cid, "days": 30,
        "quota_gb": 1, "transport": "grpc",
    })
    assert r.status_code == 200, r.text
    assert calls.get("path") is None


def test_client_path_cannot_override_configuration_for_any_role(client):
    h = _login(client)
    cfg = next(c for c in client.get("/api/configs/", headers=h).json()
               if c["name"] == "ORANGE PREMIUM")
    r = client.post("/api/clients/", headers=h, json={
        "username": "forged-path@ct", "config_id": cfg["id"],
        "days": 30, "quota_gb": 1, "path": "/forged",
    })
    assert r.status_code == 403
    assert "PATH" in r.json()["detail"]
    assert not [c for c in client.get("/api/clients/", headers=h).json()["items"]
                if c["username"] == "forged-path@ct"]


def test_validation_and_engine_errors_do_not_leak_raw_details(client, monkeypatch):
    # FastAPI's default 422 response includes submitted values; ours must not.
    r = client.post("/api/auth/login", json={"username": "boss@ct"})
    assert r.status_code == 422
    assert r.json()["error_code"] == "validation"
    assert r.json()["incident_id"].startswith("CT-")
    assert "password" not in r.text and "secret1" not in r.text

    # A raw engine/nginx failure is logged with an incident but is not returned.
    from app.services import endpoints, xray_accounts
    monkeypatch.setattr(xray_accounts, "reality_available", lambda *a, **k: (False, None))
    monkeypatch.setattr(xray_accounts, "add_client",
                        lambda *a, **k: (False, "nginx: [emerg] bad /etc/nginx/config:1"))
    # ensure_endpoint is imported locally in the route; defer it explicitly.
    monkeypatch.setattr(endpoints, "ensure_endpoint", lambda *a, **k: (True, "deferred", None, True))
    h = _login(client)
    cfg = next(c for c in client.get("/api/configs/", headers=h).json()
               if c["name"] == "ORANGE PREMIUM")
    r = client.post("/api/clients/", headers=h, json={
        "username": "raw-error@ct", "config_id": cfg["id"],
        "days": 30, "quota_gb": 1,
    })
    assert r.status_code == 400
    assert r.json()["error_code"] == "protocol"
    assert r.json()["incident_id"].startswith("CT-")
    assert "/etc/nginx" not in r.text and "emerg" not in r.text


def test_engine_warning_is_not_a_false_success_and_rolls_back(client, monkeypatch):
    from app.services import endpoints, xray_accounts
    h = _login(client)
    monkeypatch.setattr(xray_accounts, "reality_available", lambda *a, **k: (False, None))
    monkeypatch.setattr(xray_accounts, "add_client", lambda *a, **k: (True, "mock added"))
    monkeypatch.setattr(endpoints, "ensure_endpoint", lambda *a, **k: (True, "deferred", None, True))
    cfg = next(c for c in client.get("/api/configs/", headers=h).json()
               if c["name"] == "ORANGE PREMIUM")
    r = client.post("/api/clients/", headers=h, json={
        "username": "engine-warning@ct", "config_id": cfg["id"],
        "days": 30, "quota_gb": 1,
    })
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    monkeypatch.setattr(xray_accounts, "remove_client",
                        lambda *a, **k: (False, "raw engine failure /etc/xray/private"))
    r = client.post(f"/api/clients/{cid}/suspend", headers=h)
    assert r.status_code == 409
    assert r.json()["error_code"] == "protocol"
    assert r.json()["incident_id"].startswith("CT-")
    assert "/etc/xray" not in r.text and "raw engine failure" not in r.text
    assert client.get(f"/api/clients/{cid}", headers=h).json()["status"] == "active"
    # Deletion is refused too: no refund and no panel row removal.
    r = client.delete(f"/api/clients/{cid}", headers=h)
    assert r.status_code == 409
    assert client.get(f"/api/clients/{cid}", headers=h).status_code == 200


def test_raw_logs_are_private_to_the_local_terminal(client, monkeypatch):
    from app.routes import bot as bot_route
    h = _login(client)
    raw = "journalctl: /etc/ct/private.log\nsecret diagnostic"
    monkeypatch.setattr(bot_route, "tail_log", lambda *a, **k: {"ok": True, "log": raw})
    r = client.get("/api/bot/logs", headers=h)
    assert r.status_code == 403
    assert r.json()["error_code"] == "permission"
    assert r.json()["incident_id"].startswith("CT-")
    assert raw not in r.text and "/etc/ct" not in r.text
    # A header alone is not sufficient outside the loopback terminal.
    r = client.get("/api/bot/logs", headers={**h, "X-CT-Terminal": "1"})
    assert r.status_code == 403
    # Exercise the explicit local-terminal branch without claiming a real VPS
    # terminal test in this sandbox.
    monkeypatch.setattr(bot_route, "is_local_terminal_request", lambda _req: True)
    r = client.get("/api/bot/logs", headers=h)
    assert r.status_code == 200 and r.json()["log"] == raw


def test_first_start_is_recorded_once_and_user_list_is_super_admin_only(client, monkeypatch, tmp_path):
    h = _login(client)
    boss_id = client.get("/api/users/?q=boss@ct", headers=h).json()["items"][0]["id"]
    r = client.post("/api/users/", headers=h, json={
        "username": "rev@ct", "password": "secret1", "role": "reseller",
        "days": 30, "quota_gb": 50,
    })
    assert r.status_code == 200, r.text
    rev_id = r.json()["id"]
    monkeypatch.setenv("CT_BOT_ENV", str(tmp_path / "bot.env"))
    r = client.put("/api/bot/settings", headers=h, json={
        "token": "123456:ABC-DEF_fake_token_for_tests", "enabled": True,
        "admins": [{"tg_id": 555, "user_id": boss_id},
                   {"tg_id": 556, "user_id": rev_id}],
    })
    assert r.status_code == 200, r.text
    secret = client.post("/api/bot/init", headers=h).json()["service_secret"]

    first = _action(client, secret, 999, "register_start",
                    {"username": "alice", "first_name": "Alice"})
    assert first.status_code == 200, first.text
    assert first.json()["is_new"] is True
    assert first.json()["notify"] == [555]
    second = _action(client, secret, 999, "register_start",
                     {"username": "alice", "first_name": "Alice"})
    assert second.status_code == 200, second.text
    assert second.json()["is_new"] is False
    assert second.json()["notify"] == []

    users = _action(client, secret, 555, "bot_users")
    assert users.status_code == 200, users.text
    assert len([u for u in users.json()["items"] if u["tg_id"] == 999]) == 1
    forbidden = _action(client, secret, 556, "bot_users")
    assert forbidden.status_code == 403
