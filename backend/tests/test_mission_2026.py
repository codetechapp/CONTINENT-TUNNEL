"""Mission 2026-12-26 — tests for the complete overhaul.

Covers: quota display keys, no silent unlimited, uniform 7-30 day durations,
one free PATH per VMess/VLESS configuration + real endpoint provisioning,
config attribution enforced server-side (incl. reseller delegation),
Telegram access-request flow, and static checks of the bot/terminal/panel.
"""
import json
import os
import shutil
import subprocess
import tempfile

import pytest

from app.models import Client, User, VpnConfig, Assignment
from app.routes import clients as clients_mod
from app.services import xray_accounts, endpoints

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def login(client, username="boss@ct", password="secret1"):
    r = client.post("/api/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def mock_xray(monkeypatch):
    monkeypatch.setattr(clients_mod.xray_accounts, "add_client", lambda *a, **k: (True, "xray mock: added"))
    monkeypatch.setattr(clients_mod.xray_accounts, "remove_client", lambda *a, **k: (True, "xray mock: removed"))
    monkeypatch.setattr(clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))


def cfg_id(client, h, name="ORANGE PREMIUM"):
    return [c["id"] for c in client.get("/api/configs/", headers=h).json() if c["name"] == name][0]


def make_user(client, h, username, role="reseller", quota_gb=100, **extra):
    body = {"username": username, "password": "secret1", "role": role, "days": 30, "quota_gb": quota_gb}
    body.update(extra)
    r = client.post("/api/users/", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ── §6 — quota display: the exact value, never a silent "unlimited" ─────────
def test_quota_me_returns_bytes_keys_and_exact_values(client):
    h = login(client)
    uid = make_user(client, h, "rev@ct", quota_gb=100)
    hr = login(client, "rev@ct")
    q = client.get("/api/quotas/me", headers=hr).json()
    assert q["allocated_bytes"] == 100 * 1024**3          # the panel reads this key
    assert q["remaining_bytes"] == 100 * 1024**3
    assert q["used_bytes"] == 0
    assert q["unlimited"] is False                        # 100 Go is NOT "Illimité"
    assert q["remaining"] == 100 * 1024**3                # legacy alias kept


def test_quota_zero_is_limited_zero_not_unlimited(client):
    h = login(client)
    uid = make_user(client, h, "zero@ct", quota_gb=0)
    hr = login(client, "zero@ct")
    q = client.get("/api/quotas/me", headers=hr).json()
    assert q["allocated_bytes"] == 0
    assert q["unlimited"] is False
    u = client.get("/api/users/?q=zero@ct", headers=h).json()["items"][0]
    assert u["attributed_bytes"] == 0


def test_non_super_admin_cannot_create_unlimited_account(client):
    h = login(client)
    ha = login(client, "adm@ct")
    # missing quota for a non-super-admin creator → refused, never "unlimited"
    r = client.post("/api/users/", headers=ha,
                    json={"username": "nonq@ct", "password": "secret1", "role": "reseller", "days": 30})
    assert r.status_code == 400
    # super admin may still create a genuinely unlimited account (None)
    r = client.post("/api/users/", headers=h,
                    json={"username": "unlim@ct", "password": "secret1", "role": "reseller", "days": 30})
    assert r.status_code == 200
    db_user = client.get("/api/users/?q=unlim@ct", headers=h).json()["items"][0]
    assert db_user["attributed_bytes"] is None


# ── §2.5 — uniform 7-30 day durations, renewal max 30, no bypass ────────────
def test_duration_7_30_enforced_for_super_admin_too(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    cid = cfg_id(client, h)
    for days in (1, 3, 6, 31, 90, 365):
        r = client.post("/api/clients/", headers=h,
                        json={"username": f"d{days}@x", "config_id": cid, "days": days, "quota_gb": 1})
        assert r.status_code == 400, f"days={days} must be refused for every role"
    r = client.post("/api/clients/", headers=h,
                    json={"username": "d30@x", "config_id": cid, "days": 30, "quota_gb": 1})
    assert r.status_code == 200, r.text


def test_renewal_max_30_days_no_bypass(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    cid = cfg_id(client, h)
    r = client.post("/api/clients/", headers=h,
                    json={"username": "ren@x", "config_id": cid, "days": 30, "quota_gb": 1})
    cid2 = r.json()["id"]
    for days in (31, 90):
        r = client.post(f"/api/clients/{cid2}/renew?days={days}", headers=h)
        assert r.status_code == 400
    r = client.post(f"/api/clients/{cid2}/renew?days=30", headers=h)
    assert r.status_code == 200, r.text


# ── §1 — one free PATH per VMess/VLESS configuration ────────────────────────
def test_config_path_free_optional_and_editable(client):
    h = login(client)
    # custom path accepted
    r = client.post("/api/configs/", headers=h, json={
        "name": "CFG VPN", "protocol": "VLESS", "transport": "ws", "path": "/vpn", "ports": "443"})
    assert r.status_code == 200, r.text
    # empty path accepted (no imposed value)
    r = client.post("/api/configs/", headers=h, json={
        "name": "CFG EMPTY", "protocol": "VMess", "transport": "ws", "path": "", "ports": "443"})
    assert r.status_code == 200, r.text
    empty = [c for c in client.get("/api/configs/", headers=h).json() if c["name"] == "CFG EMPTY"][0]
    assert empty["path"] is None
    # invalid path (no leading /) refused
    r = client.post("/api/configs/", headers=h, json={
        "name": "CFG BAD", "protocol": "VLESS", "transport": "ws", "path": "vpn", "ports": "443"})
    assert r.status_code == 400
    # edit: change the PATH of the configuration (§5.1)
    vid = [c["id"] for c in client.get("/api/configs/", headers=h).json() if c["name"] == "CFG VPN"][0]
    r = client.put(f"/api/configs/{vid}", headers=h, json={"path": "/ws2", "ports": "443"})
    assert r.status_code == 200, r.text
    assert r.json()["path"] == "/ws2"
    # non super admin cannot edit
    ha = login(client, "adm@ct")
    r = client.put(f"/api/configs/{vid}", headers=ha, json={"path": "/hack"})
    assert r.status_code == 403


def test_client_creation_uses_configuration_path(monkeypatch, client):
    """The PATH is stored on the configuration and used automatically — the
    creator does not have to repeat it (and SSH never receives one)."""
    calls = {}

    def fake_add(protocol, transport, username, secret, **kw):
        calls.update(kw)
        return True, "mock"

    monkeypatch.setattr(clients_mod.xray_accounts, "add_client", fake_add)
    monkeypatch.setattr(clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))
    h = login(client)
    r = client.post("/api/configs/", headers=h, json={
        "name": "CFG PATH AUTO", "protocol": "VLESS", "transport": "ws", "path": "/vpn", "ports": "443"})
    assert r.status_code == 200
    cid = r.json()["id"]
    r = client.post("/api/clients/", headers=h,
                    json={"username": "pathauto@x", "config_id": cid, "days": 30, "quota_gb": 1})
    assert r.status_code == 200, r.text
    assert calls.get("path") == "/vpn", f"config PATH must be used automatically, got {calls}"
    acc = r.json()["account"]
    assert acc.get("path") == "/vpn"
    assert "path=/vpn" in r.json()["uri"] or "path%3D" in r.json()["uri"] or "/vpn" in r.json()["uri"]


# ── §4 — REAL endpoint provisioning (Xray inbound + nginx location) ─────────
def _tmp_engine(tmp_path, monkeypatch):
    conf = tmp_path / "xray.json"
    shutil.copy2(os.path.join(REPO, "module", "xray_config_full.json"), conf)
    monkeypatch.setattr(xray_accounts, "XRAY_BIN", str(tmp_path / "no-xray-binary"))
    site = tmp_path / "ct-panel"
    site.write_text("server {\n    listen 443 ssl;\n    server_name example.com;\n"
                    "    location / {\n        proxy_pass http://127.0.0.1:8000;\n    }\n}\n")
    monkeypatch.setattr(endpoints, "_reload_nginx", lambda p: "nginx reloaded (test)")
    return str(conf), str(site)


def test_endpoint_provisioning_custom_path_is_real(tmp_path, monkeypatch):
    conf, site = _tmp_engine(tmp_path, monkeypatch)
    before = json.load(open(conf))
    n_inbounds = len(before["inbounds"])
    ok, detail, port, deferred = endpoints.ensure_endpoint(
        "VLESS", "ws", "/vpn", config_path=conf, nginx_path=site, domain="example.com", restart=False)
    assert ok, detail
    assert not deferred and port
    after = json.load(open(conf))
    assert len(after["inbounds"]) == n_inbounds + 1          # a NEW inbound, existing ones untouched
    new_ib = [ib for ib in after["inbounds"] if ib.get("port") == port][0]
    assert new_ib["listen"] == "127.0.0.1"                   # loopback: nginx is the external entry
    assert new_ib["streamSettings"]["wsSettings"]["path"] == "/vpn"
    assert new_ib["protocol"] == "vless"
    nginx = open(site).read()
    assert "location /vpn {" in nginx
    assert f"proxy_pass http://127.0.0.1:{port};" in nginx
    # idempotent: a second call reuses the same inbound
    ok2, _, port2, _ = endpoints.ensure_endpoint(
        "VLESS", "ws", "/vpn", config_path=conf, nginx_path=site, domain="example.com", restart=False)
    assert ok2 and port2 == port
    assert len(json.load(open(conf))["inbounds"]) == n_inbounds + 1


def test_add_client_targets_the_configuration_path(tmp_path, monkeypatch):
    conf, site = _tmp_engine(tmp_path, monkeypatch)
    ok, detail, port, _ = endpoints.ensure_endpoint(
        "VMess", "ws", "/custom", config_path=conf, nginx_path=site, domain="example.com", restart=False)
    assert ok, detail
    ok, detail = xray_accounts.add_client("VMess", "ws", "realuser1", "11111111-2222-3333-4444-555555555555",
                                          config_path=conf, restart=False, path="/custom")
    assert ok, detail
    cfg = json.load(open(conf))
    with_acc = [ib for ib in cfg["inbounds"]
                if any(c.get("email") == "realuser1" for c in ib.get("settings", {}).get("clients", []))]
    assert len(with_acc) == 1                                  # ONE inbound, not all of them
    assert with_acc[0]["streamSettings"]["wsSettings"]["path"] == "/custom"
    ok, _ = xray_accounts.remove_client("realuser1", config_path=conf, restart=False)
    assert ok
    cfg = json.load(open(conf))
    assert not [ib for ib in cfg["inbounds"]
                if any(c.get("email") == "realuser1" for c in ib.get("settings", {}).get("clients", []))]


def test_endpoint_deferred_honestly_without_engine(tmp_path, monkeypatch):
    monkeypatch.setattr(xray_accounts, "XRAY_CONFIG", str(tmp_path / "missing.json"))
    ok, detail, port, deferred = endpoints.ensure_endpoint("VLESS", "ws", "/vpn",
                                                           nginx_path=str(tmp_path / "no-site"))
    assert ok and deferred and port is None
    assert "deferred" in detail


# ── §5/§12 — attribution enforced by the backend, incl. delegation ──────────
def test_config_attribution_enforced_and_delegable(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    cid = cfg_id(client, h)
    other = client.post("/api/configs/", headers=h, json={
        "name": "OTHER CFG", "protocol": "VLESS", "transport": "ws", "path": "/other", "ports": "443"})
    other_id = other.json()["id"]
    # reseller WITH sub-creation permission and ONE configuration of its own
    rev = make_user(client, h, "rev@ct", quota_gb=100, can_create_sub=True)
    client.post(f"/api/configs/{cid}/assign", headers=h, json={"user_id": rev})
    hr = login(client, "rev@ct")
    # creating a client on a config NOT assigned to it → 403 (was possible before)
    r = client.post("/api/clients/", headers=hr,
                    json={"username": "noacc@x", "config_id": other_id, "days": 30, "quota_gb": 1})
    assert r.status_code == 403
    # delegating a resource it does NOT hold → 403 (no privilege elevation)
    r = client.post("/api/users/", headers=hr, json={
        "username": "sub@ct", "password": "secret1", "role": "sub_reseller", "days": 30,
        "quota_gb": 10, "config_ids": [other_id]})
    assert r.status_code == 403
    # delegating its OWN configuration → allowed, assignment really created
    r = client.post("/api/users/", headers=hr, json={
        "username": "sub@ct", "password": "secret1", "role": "sub_reseller", "days": 30,
        "quota_gb": 10, "config_ids": [cid]})
    assert r.status_code == 200, r.text
    sub = r.json()["id"]
    hs = login(client, "sub@ct")
    r = client.post("/api/clients/", headers=hs,
                    json={"username": "subclient@x", "config_id": cid, "days": 30, "quota_gb": 1})
    assert r.status_code == 200, r.text
    # the reseller can REMOVE the configuration from the sub-reseller
    r = client.put(f"/api/users/{sub}/resources", headers=hr, json={"config_ids": [], "node_ids": []})
    assert r.status_code == 200, r.text
    r = client.post("/api/clients/", headers=hs,
                    json={"username": "subclient2@x", "config_id": cid, "days": 30, "quota_gb": 1})
    assert r.status_code == 403, "attribution removal must take effect immediately"


# ── §2.1 — Telegram access requests: ask → admin sees → accept/refuse ──────
def _bot_secret(client, h, monkeypatch, admins):
    monkeypatch.setenv("CT_BOT_ENV", os.path.join(tempfile.gettempdir(), "ct-bot-mission.env"))
    r = client.put("/api/bot/settings", headers=h,
                   json={"token": "123456:ABC-DEF_fake_token_for_tests", "enabled": True, "admins": admins})
    assert r.status_code == 200, r.text
    r = client.post("/api/bot/init", headers=h)
    return r.json()["service_secret"]


def _action(client, secret, tg_id, action, params=None):
    return client.post("/api/bot/action", headers={"X-Bot-Secret": secret},
                       json={"tg_id": tg_id, "action": action, "params": params or {}})


def test_telegram_access_request_full_flow(client, monkeypatch):
    h = login(client)
    boss_id = client.get("/api/users/?q=boss@ct", headers=h).json()["items"][0]["id"]
    rev = make_user(client, h, "rev@ct", quota_gb=50)
    secret = _bot_secret(client, h, monkeypatch, [{"tg_id": 555, "user_id": boss_id}])
    # unknown telegram user → not authorized
    r = _action(client, secret, 999, "summary")
    assert r.status_code == 403 and "not authorized" in r.json()["detail"]
    # the user asks for access with a message
    r = _action(client, secret, 999, "request_access", {"message": "I want to resell VPN", "username": "alice"})
    assert r.status_code == 200, r.text
    req_id = r.json()["request_id"]
    assert r.json()["notify"] == [555]                       # super admin notified
    # duplicate request → same pending request, no spam
    r2 = _action(client, secret, 999, "request_access", {"message": "again"})
    assert r2.json()["request_id"] == req_id and r2.json()["notify"] == []
    assert _action(client, secret, 999, "access_status").json()["status"] == "pending"
    # super admin sees the request WITH the sender's telegram id
    r = _action(client, secret, 555, "access_requests")
    assert r.status_code == 200
    items = r.json()["items"]
    assert any(i["id"] == req_id and i["tg_id"] == 999 and i["tg_username"] == "alice" for i in items)
    # non super admin cannot handle requests
    r = _action(client, secret, 999, "access_requests")
    assert r.status_code == 403
    # refuse → requester status updated
    r = _action(client, secret, 555, "access_decide", {"request_id": req_id, "decision": "refuse"})
    assert r.status_code == 200 and r.json()["status"] == "refused"
    assert _action(client, secret, 999, "access_status").json()["status"] == "refused"
    # a new request can be ACCEPTED and mapped to a panel account
    r = _action(client, secret, 998, "request_access", {"message": "please"})
    req2 = r.json()["request_id"]
    r = _action(client, secret, 555, "access_decide",
                {"request_id": req2, "decision": "accept", "user_id": rev})
    assert r.status_code == 200 and r.json()["status"] == "accepted"
    # the user can now use the bot WITH the reseller's permissions
    r = _action(client, secret, 998, "summary")
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "reseller" and r.json()["user"] == "rev@ct"


def test_bot_gateway_permissions_and_pagination(client, monkeypatch):
    mock_xray(monkeypatch)
    h = login(client)
    rev = make_user(client, h, "rev@ct", quota_gb=100)
    cid = cfg_id(client, h)
    client.post(f"/api/configs/{cid}/assign", headers=h, json={"user_id": rev})
    hr = login(client, "rev@ct")
    for i in range(10):
        r = client.post("/api/clients/", headers=hr,
                        json={"username": f"pg{i}@x", "config_id": cid, "days": 30, "quota_gb": 1})
        assert r.status_code == 200, r.text
    secret = _bot_secret(client, h, monkeypatch, [{"tg_id": 777, "user_id": rev}])
    r = _action(client, secret, 777, "summary")
    perm = r.json()["permissions"]
    assert perm["role"] == "reseller"
    assert perm["can_manage_bot"] is False and perm["can_manage_configs"] is False
    assert perm["creatable_roles"] == []                     # no sub-creation by default
    r = _action(client, secret, 777, "clients", {"page": 1, "per": 8})
    assert r.json()["total"] == 10 and len(r.json()["items"]) == 8
    r = _action(client, secret, 777, "clients", {"page": 2, "per": 8})
    assert len(r.json()["items"]) == 2
    r = _action(client, secret, 777, "protocols")
    cfg = r.json()["configs"][0]
    assert cfg["protocol"] == "VLESS" and cfg["path"] == "/ws"   # details for navigation
    # client detail by id (bot buttons carry ids)
    item = _action(client, secret, 777, "clients", {"per": 1}).json()["items"][0]
    r = _action(client, secret, 777, "client_detail", {"username": item["id"]})
    assert r.status_code == 200 and r.json()["username"] == item["username"]


# ── static guards: bot identity, terminal version/normalization, panel ──────
def test_bot_identity_and_buttons():
    src = open(os.path.join(REPO, "bot", "ppsbot.py")).read()
    assert "PPS TECH" not in src and "🜲" not in src and "👑" not in src, \
        "no PPS TECH signature nor crown in the Telegram bot (§2)"
    assert "InlineKeyboardButton" in src and "callback_query_handler" in src
    assert "request_access" in src and "access_decide" in src
    assert "SESSION_TTL" in src, "navigation sessions must expire"


def test_terminal_version_and_normalization():
    ui = open(os.path.join(REPO, "terminal", "ct_ui.sh")).read()
    assert 'CT_VERSION="1.0.2"' in ui                       # single version source
    assert "norm_choice" in ui and "read_choice" in ui
    assert "backdrop" not in ui
    menu = open(os.path.join(REPO, "terminal", "menu.sh")).read()
    assert "read_choice c" in menu and "--version" in menu
    upd = open(os.path.join(REPO, "terminal", "update.sh")).read()
    assert "Backup" in upd or "backup" in upd
    # real bash execution of the normalization rules
    script = '. "$1"; for v in "01" "1" "00" "0" "a" "A" " 2 "; do printf "%s=>%s\\n" "$v" "$(norm_choice "$v")"; done; norm_choice "" || echo "empty=>refused"'
    out = subprocess.run(["bash", "-c", script, "bash", os.path.join(REPO, "terminal", "ct_ui.sh")],
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    lines = dict(l.split("=>") for l in out.stdout.strip().splitlines())
    assert lines["01"] == "1" and lines["1"] == "1"
    assert lines["00"] == "0" and lines["0"] == "0"
    assert lines["a"] == "A" and lines["A"] == "A"
    assert lines[" 2 "] == "2"
    assert lines["empty"] == "refused"


def test_panel_visual_and_config_path():
    css = open(os.path.join(REPO, "panel", "styles.css")).read()
    assert "backdrop-filter" in css and "::-webkit-scrollbar" in css
    assert "appearance:none" in css
    js = open(os.path.join(REPO, "panel", "app.js")).read()
    assert "cfgPathHint" in js and "openEditConfig" in js
    assert "data-cfg-edit" in js
