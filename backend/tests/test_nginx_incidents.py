"""Regressions for the VPS nginx provisioning failure and incident handling.

These tests use fake binaries/subprocess results: nginx is not installed in the
development sandbox, so no real nginx or VPS test is claimed here.
"""
import json
import os
import shutil
from types import SimpleNamespace

from app.services import endpoints


ORIGINAL_SITE = (
    "map $http_upgrade $connection_upgrade {\n"
    "    default upgrade;\n"
    "    '' close;\n"
    "}\n"
    "server {\n"
    "    listen 443 ssl;\n"
    "    server_name example.com;\n"
    "    location / {\n"
    "        proxy_pass http://127.0.0.1:8000;\n"
    "    }\n"
    "}\n"
)


def _linked_site(tmp_path):
    site = tmp_path / "ct-panel"
    site.write_text(ORIGINAL_SITE, encoding="utf-8")
    enabled = tmp_path / "sites-enabled"
    enabled.mkdir()
    os.symlink(site, enabled / "ct-panel")
    return site, enabled


def test_linked_site_is_validated_by_main_nginx_config(tmp_path):
    site, enabled = _linked_site(tmp_path)
    args, mode, tmp = endpoints._nginx_test_args(str(site), [str(enabled)])
    assert args == ["nginx", "-t"]
    assert mode == "main"
    assert tmp is None
    # In particular, the site fragment is never passed as `nginx -c`.
    assert str(site) not in args


def test_unlinked_site_gets_an_http_wrapper_not_a_main_config(tmp_path):
    site = tmp_path / "ct-panel"
    site.write_text(ORIGINAL_SITE, encoding="utf-8")
    args, mode, tmp = endpoints._nginx_test_args(str(site), [str(tmp_path / "missing")])
    try:
        assert mode == "wrapper"
        assert args[:2] == ["nginx", "-t"]
        wrapper = args[args.index("-c") + 1]
        assert wrapper != str(site)
        text = open(wrapper, encoding="utf-8").read()
        assert "events {}" in text and "http {" in text
        assert f"include {site};" in text
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def test_nginx_failure_is_sanitized_and_logged(tmp_path, monkeypatch, caplog):
    site, enabled = _linked_site(tmp_path)
    calls = []

    def fake_which(name):
        return "/usr/sbin/nginx" if name == "nginx" else None

    def fake_run(args, **kwargs):
        calls.append(args)
        return SimpleNamespace(returncode=1, stdout="",
                               stderr='nginx: [emerg] "map" directive is not allowed here in /etc/nginx/sites-available/ct-panel:1')

    monkeypatch.setattr(endpoints.shutil, "which", fake_which)
    monkeypatch.setattr(endpoints.subprocess, "run", fake_run)
    ok, note = endpoints._reload_nginx(str(site), [str(enabled)])
    assert not ok
    assert calls == [["nginx", "-t"]]
    assert "incident CT-" in note
    assert "/etc/nginx" not in note and "map" not in note
    assert "INCIDENT" in caplog.text and "/etc/nginx" in caplog.text


def test_missing_nginx_is_deferred_not_success(tmp_path, monkeypatch):
    site, enabled = _linked_site(tmp_path)
    monkeypatch.setattr(endpoints.shutil, "which", lambda _name: None)
    ok, note = endpoints._reload_nginx(str(site), [str(enabled)])
    assert not ok
    assert note.startswith("deferred:")


def test_ensure_endpoint_propagates_nginx_deferral(tmp_path, monkeypatch):
    xpath = tmp_path / "config.json"
    xpath.write_text(json.dumps({
        "inbounds": [{
            "protocol": "vless", "port": 18080,
            "streamSettings": {"network": "ws", "wsSettings": {"path": "/test"}},
        }],
    }))
    monkeypatch.setattr(endpoints.xray_accounts, "XRAY_CONFIG", str(xpath))
    monkeypatch.setattr(endpoints, "_wire_nginx",
                        lambda *args: (False, "deferred: nginx unavailable"))
    ok, note, port, deferred = endpoints.ensure_endpoint(
        "vless", "ws", "/test", restart=False)
    assert not ok
    assert port == 18080
    assert deferred
    assert "nginx wiring failed: deferred:" in note


def test_existing_incident_reference_is_propagated():
    from app.errors import safe_http_error
    exc = safe_http_error(400, "configuration", "The external endpoint could not be provisioned.",
                          "nginx failed (incident CT-ABCDEF12) /etc/nginx/private")
    assert exc.headers["X-Incident-Id"] == "CT-ABCDEF12"
    assert exc.detail.count("incident CT-ABCDEF12") == 1
    assert "/etc/nginx" not in exc.detail


def test_wire_nginx_restores_backup_on_validation_failure(tmp_path, monkeypatch):
    site = tmp_path / "ct-panel"
    site.write_text(ORIGINAL_SITE, encoding="utf-8")
    monkeypatch.setattr(endpoints, "_reload_nginx",
                        lambda _p: (False, "nginx configuration check failed (incident CT-TEST)"))
    ok, detail = endpoints._wire_nginx("/vpn", 14000, "ws", "example.com", str(site))
    assert not ok
    assert "original nginx config restored" in detail
    assert site.read_text(encoding="utf-8") == ORIGINAL_SITE
    assert "location /vpn" not in site.read_text(encoding="utf-8")
