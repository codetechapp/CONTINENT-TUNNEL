"""Cycle-1 audit fixes regression tests: honest settings, real traffic collector,
bot authentication — nothing claims success that was not executed."""
import json
import os
import subprocess
import sys

TMP = "/tmp/ct_audit_state"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # repo root


def test_panel_settings_honest_and_persisted(client, monkeypatch):
    monkeypatch.setenv("CT_STATE_DIR", TMP)
    h = login(client)
    r = client.put("/api/settings/panel", headers=h,
                   json={"domain": "vpn2.example.com", "port": 8443, "path": "/"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    # 'done' lists only what was executed — the settings file really exists
    assert any("settings saved" in d for d in body["done"]), body["done"]
    saved = json.load(open(os.path.join(TMP, "panel-settings.json")))
    assert saved["domain"] == "vpn2.example.com" and saved["port"] == 8443
    # nginx honestly reported as untouched when absent — never a fake success
    assert "not present" in body["nginx"] or "updated" in body["nginx"]
    # manual steps always listed (DNS + certbot) — never claimed as done
    assert any("certbot" in m for m in body["manual_steps"])
    assert any("DNS" in m for m in body["manual_steps"])
    assert "Only executed actions" in body["note"]


def test_panel_settings_validates_and_restricts(client, monkeypatch):
    monkeypatch.setenv("CT_STATE_DIR", TMP)
    h = login(client)
    # invalid domain -> 400
    r = client.put("/api/settings/panel", headers=h, json={"domain": "not a domain!", "port": 8443})
    assert r.status_code == 400
    # invalid port -> 400
    r = client.put("/api/settings/panel", headers=h, json={"domain": "ok.example.com", "port": 99999})
    assert r.status_code == 400
    # non super-admin -> 403
    ha = login(client, "adm@ct", "secret1")
    r = client.put("/api/settings/panel", headers=ha, json={"domain": "ok.example.com", "port": 8443})
    assert r.status_code == 403


def test_traffic_collector_real_and_honest(tmp_path):
    """The documented command exists, runs, and reports 'unavailable' honestly
    when the Xray log is missing (never invents zeros as success)."""
    db = tmp_path / "tc.db"
    env = dict(os.environ)
    env["CT_DATABASE_URL"] = f"sqlite:///{db}"
    env["CT_XRAY_LOG"] = str(tmp_path / "missing-access.log")
    r = subprocess.run([sys.executable, "tools/traffic_collector.py"],
                       capture_output=True, text=True, env=env, timeout=60,
                       cwd=REPO)
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out["status"] == "unavailable" and out["reason"]


def test_bot_requires_real_backend_auth(monkeypatch):
    """Without any backend credentials the bot reports a clear auth error
    instead of silently sending unauthenticated requests."""
    monkeypatch.delenv("CT_API_TOKEN", raising=False)
    monkeypatch.delenv("CT_API_USER", raising=False)
    monkeypatch.delenv("CT_API_PASS", raising=False)
    monkeypatch.delenv("CT_BOT_TOKEN", raising=False)
    sys.path.insert(0, REPO)
    import importlib
    import bot.ppsbot as botmod
    importlib.reload(botmod)
    r = botmod.api("GET", "/api/users/")
    assert r["ok"] is False and "not authenticated" in r["error"]


def login(c, user="boss@ct", pw="secret1"):
    r = c.post("/api/auth/login", json={"username": user, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["access_token"]}
