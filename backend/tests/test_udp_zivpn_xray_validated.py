"""UDP-Custom / ZiVPN / VLESS / VMess / Trojan — owner-validated logic (2026-12-25).

REAL engine verification: the bundled Xray binary (module/bin/Xray-linux-64.zip)
validates every config modification made by xray_accounts — nothing simulated.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

os.environ.setdefault("CT_DATABASE_URL", "sqlite:///" + tempfile.mktemp(suffix=".db"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import User, VpnConfig
from app.auth import hash_password
from app.services.protocols import PROTOCOL_FIELDS, validate_client_fields, XRAY_TRANSPORTS_WIRED
from app.services import engines, xray_accounts
import app.routes.clients as clients_mod

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
XRAY_ZIP = os.path.join(REPO, "module", "bin", "Xray-linux-64.zip")
XRAY_CONF = os.path.join(REPO, "module", "xray_config_full.json")


# ── specs & field validation ─────────────────────────────────────────────────
def test_validated_fields_flags():
    for p in ("SSH", "UDP-Custom", "ZiVPN"):
        assert PROTOCOL_FIELDS[p]["validated"] is True
        names = {f["name"] for f in PROTOCOL_FIELDS[p]["fields"]}
        assert "transport" not in names and "path" not in names
    for p in ("VLESS", "VMess", "Trojan"):
        names = {f["name"] for f in PROTOCOL_FIELDS[p]["fields"]}
        assert "transport" in names  # real, wired transports only


def test_udp_zivpn_field_validation():
    _, err = validate_client_fields("UDP-Custom", {"username": "Bad@X", "password": "p"})
    assert err, "system-unsafe username refused"
    _, err = validate_client_fields("UDP-Custom", {"username": "udpuser", "password": "p1", "path": "/x"})
    assert err and "PATH" in err
    clean, err = validate_client_fields("UDP-Custom", {"username": "udpuser", "password": "pass12"})
    assert err == "" and clean["username"] == "udpuser"
    _, err = validate_client_fields("ZiVPN", {"username": "zuser", "password": "bad:pass"})
    assert err, "password with ':' refused"
    clean, err = validate_client_fields("ZiVPN", {"username": "zuser", "password": "zpass12"})
    assert err == ""


def test_xray_field_validation_only_wired_transports():
    clean, err = validate_client_fields("VLESS", {"username": "vlessu", "transport": "mkcp"})
    assert err and "really wired" in err, "unwired transports must be refused"
    clean, err = validate_client_fields("VLESS", {"username": "vlessu", "transport": "tcp"})
    assert err, "tcp/reality direct is refused unless really configured"
    clean, err = validate_client_fields("VLESS", {"username": "vlessu", "transport": "ws", "security": "tls", "path": "/vl"})
    assert err == "" and clean["path"] == "/vl"
    clean, err = validate_client_fields("VLESS", {"username": "vlessu", "transport": "grpc", "path": "/x"})
    assert err and "no 'PATH'" in err, "gRPC must refuse a PATH field"
    clean, err = validate_client_fields("VMess", {"username": "vmessu", "transport": "xhttp"})
    assert err, "xhttp is wired for VLESS only — VMess must refuse it"
    clean, err = validate_client_fields("VLESS", {"username": "vlessv", "transport": "reality"})
    assert err, "reality refused when not really configured in the engine"
    clean, err = validate_client_fields("VLESS", {"username": "vlessv", "transport": "reality", "_reality_available": True})
    assert err == ""
    assert XRAY_TRANSPORTS_WIRED["VLESS"] == ["ws", "grpc", "xhttp"]


# ── API flows (engine mocked at the boundary) ────────────────────────────────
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
    s.add(VpnConfig(name="UDP STD", protocol="UDP-Custom", engine="udp-custom", transport="udp", ports="1-65535"))
    s.add(VpnConfig(name="ZIVPN STD", protocol="ZiVPN", engine="zivpn", transport="udp", ports="5667"))
    s.add(VpnConfig(name="VLESS STD", protocol="VLESS", engine="xray", transport="ws", path="/ws", ports="443,80"))
    s.add(VpnConfig(name="TROJAN STD", protocol="Trojan", engine="xray", transport="ws", path="/tr", ports="443"))
    s.commit()
    s.close()
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def login(c):
    r = c.post("/api/auth/login", json={"username": "boss@ct", "password": "secret1"})
    return {"Authorization": "Bearer " + r.json()["access_token"]}


def cfg_id(c, h, name):
    return [x["id"] for x in c.get("/api/configs/", headers=h).json() if x["name"] == name][0]


def test_udp_custom_creation_and_card(client, monkeypatch):
    monkeypatch.setattr(engines, "provision_ssh_user", lambda u, p, d: (True, f"system user {u} provisioned"))
    monkeypatch.setattr(engines, "udp_custom_service_status", lambda: (True, "udp-custom service active (range 1-65535)"))
    h = login(client)
    r = client.post("/api/clients/", headers=h,
                    json={"username": "udpc1", "config_id": cfg_id(client, h, "UDP STD"),
                          "days": 30, "quota_gb": 10, "password": "udpPass1"})
    assert r.status_code == 200, r.text
    card = r.json()["account"]
    assert card["connection"].endswith("@udpc1:udpPass1")
    assert "1-65535" in card["port_range"] and "5667" in card["port_range"]
    assert "nothing simulated" in r.json()["traffic_accounting"]


def test_udp_custom_duplicate_system_user_refused(client, monkeypatch):
    monkeypatch.setattr(engines, "provision_ssh_user", lambda u, p, d: (True, "ok"))
    h = login(client)
    r = client.post("/api/clients/", headers=h,
                    json={"username": "daemon", "config_id": cfg_id(client, h, "UDP STD"),
                          "days": 30, "quota_gb": 10, "password": "udpPass1"})
    assert r.status_code == 400 and "already exists on this VPS" in r.json()["detail"]


def test_zivpn_creation_and_unique_password(client, monkeypatch):
    monkeypatch.setattr(engines, "provision_zivpn_user", lambda u, p, d: (True, f"ZiVPN user {u} provisioned (UDP 5667)"))
    monkeypatch.setattr(engines, "zivpn_password_in_use", lambda p: False)
    h = login(client)
    body = {"username": "ziv1", "config_id": cfg_id(client, h, "ZIVPN STD"),
            "days": 30, "quota_gb": 5, "password": "ZivKey77"}
    r = client.post("/api/clients/", headers=h, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["account"]["port_udp"] == 5667
    # same password, another username → refused (auth key uniqueness, centralized)
    body2 = dict(body, username="ziv2")
    r2 = client.post("/api/clients/", headers=h, json=body2)
    assert r2.status_code == 400 and "unique" in r2.json()["detail"]
    # engine-level duplicate too
    monkeypatch.setattr(engines, "zivpn_password_in_use", lambda p: True)
    r3 = client.post("/api/clients/", headers=h, json=dict(body, username="ziv3", password="OtherKey9"))
    assert r3.status_code == 400 and "engine" in r3.json()["detail"]


def test_vless_creation_with_wired_transport_and_links(client, monkeypatch):
    monkeypatch.setattr(clients_mod.xray_accounts, "add_client", lambda *a, **k: (True, "account added to VLESS/ws"))
    monkeypatch.setattr(clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))
    h = login(client)
    r = client.post("/api/clients/", headers=h,
                    json={"username": "vless1", "config_id": cfg_id(client, h, "VLESS STD"),
                          "days": 30, "quota_gb": 20, "transport": "ws", "security": "tls"})
    assert r.status_code == 200, r.text
    card = r.json()["account"]
    assert card["uuid"] and len(card["uuid"]) == 36, "UUID auto-generated, never typed"
    assert card["links"][0].startswith("vless://") and ":443?" in card["links"][0]
    # the configuration's own PATH (/ws) is used automatically (§1)
    assert "path=/ws" in card["links"][0]
    # suspend → real engine removal called
    monkeypatch.setattr(clients_mod.xray_accounts, "remove_client", lambda *a, **k: (True, "removed"))
    cid = r.json()["id"]
    rs = client.post(f"/api/clients/{cid}/suspend", headers=h)
    assert rs.status_code == 200 and "removed" in rs.json()["engine"]


def test_trojan_password_generated_or_chosen(client, monkeypatch):
    monkeypatch.setattr(clients_mod.xray_accounts, "add_client", lambda *a, **k: (True, "added"))
    monkeypatch.setattr(clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))
    h = login(client)
    r = client.post("/api/clients/", headers=h,
                    json={"username": "troj1", "config_id": cfg_id(client, h, "TROJAN STD"),
                          "days": 30, "quota_gb": 5, "transport": "ws", "password": "ChosenTr0jan"})
    assert r.status_code == 200
    card = r.json()["account"]
    assert card["password"] == "ChosenTr0jan"
    assert card["links"][0].startswith("trojan://ChosenTr0jan@")
    # the configuration's own PATH (/tr) is used automatically (§1)
    assert "path=/tr" in card["links"][0]


def test_unwired_transport_refused_by_api(client, monkeypatch):
    monkeypatch.setattr(clients_mod.xray_accounts, "reality_available", lambda *a, **k: (False, None))
    h = login(client)
    r = client.post("/api/clients/", headers=h,
                    json={"username": "badtr", "config_id": cfg_id(client, h, "VLESS STD"),
                          "days": 30, "quota_gb": 5, "transport": "mkcp"})
    assert r.status_code == 400 and "really wired" in r.json()["detail"]


# ── REAL engine: config manipulation validated by the REAL bundled xray binary ─
@pytest.fixture(scope="module")
def real_xray_binary(tmp_path_factory):
    d = tmp_path_factory.mktemp("xraybin")
    with zipfile.ZipFile(XRAY_ZIP) as z:
        z.extractall(d)
    os.chmod(d / "xray", 0o755)
    return str(d / "xray")


def _copy_config_with_tmp_logs(conf, tmp_path):
    """Test copy of the engine config with log paths redirected to tmp — the
    subject under test is the CONFIG STRUCTURE, not the host's log dirs."""
    cfg = json.load(open(XRAY_CONF))
    cfg.setdefault("log", {})
    cfg["log"]["access"] = str(tmp_path / "access.log")
    cfg["log"]["error"] = str(tmp_path / "error.log")
    json.dump(cfg, open(conf, "w"), indent=2)


def test_real_engine_add_and_remove_account(real_xray_binary, tmp_path, monkeypatch):
    """Copies the OWNER'S real engine config, adds/removes an account with the
    real code path, and the REAL xray binary validates every modified config."""
    conf = tmp_path / "config.json"
    _copy_config_with_tmp_logs(conf, tmp_path)
    monkeypatch.setattr(xray_accounts, "XRAY_BIN", real_xray_binary)
    monkeypatch.setattr(xray_accounts, "XRAY_CONFIG", str(conf))
    ok, detail = xray_accounts.add_client("VLESS", "ws", "realuser1", "11111111-2222-3333-4444-555555555555",
                                          config_path=str(conf), restart=False)
    assert ok, detail
    assert "validated by xray binary" in detail, "the REAL engine binary validated the modified config"
    cfg = json.load(open(conf))
    added = [c for ib in cfg["inbounds"] for c in ib.get("settings", {}).get("clients", []) or []
             if c.get("email") == "realuser1"]
    assert added and added[0]["id"] == "11111111-2222-3333-4444-555555555555"
    # duplicate inside the engine refused
    ok2, d2 = xray_accounts.add_client("VLESS", "ws", "realuser1", "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee",
                                       config_path=str(conf), restart=False)
    assert not ok2 and "already exists in the engine" in d2
    # removal with backup
    ok3, d3 = xray_accounts.remove_client("realuser1", config_path=str(conf), restart=False)
    assert ok3, d3
    cfg = json.load(open(conf))
    assert not [c for ib in cfg["inbounds"] for c in ib.get("settings", {}).get("clients", []) or []
                if c.get("email") == "realuser1"]
    assert any(f.name.startswith("config.json.bak-") for f in tmp_path.iterdir()), "backup taken before every change"


def test_real_engine_reality_inbound_structure_validated(real_xray_binary, tmp_path, monkeypatch):
    """The Reality inbound structure we ship is validated by the REAL binary
    BEFORE it ever reaches a VPS — including the real x25519 key generation."""
    conf = tmp_path / "config.json"
    cfg = json.load(open(XRAY_CONF))
    cfg.setdefault("log", {})
    cfg["log"]["access"] = str(tmp_path / "access.log")
    cfg["log"]["error"] = str(tmp_path / "error.log")
    # real key generation with the real binary
    out = subprocess.run([real_xray_binary, "x25519"], capture_output=True, text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    priv = pub = ""
    for line in out.stdout.splitlines():
        if line.startswith("PrivateKey:"):
            priv = line.split(":", 1)[1].strip()
        elif "(PublicKey):" in line:
            pub = line.split(":", 1)[1].strip()
    assert priv and pub, out.stdout
    cfg["inbounds"].append({
        "tag": "vless-reality", "listen": "0.0.0.0", "port": 443, "protocol": "vless",
        "settings": {"clients": [], "decryption": "none",
                     "fallbacks": [{"dest": "127.0.0.1:8443"}]},
        "streamSettings": {"network": "tcp", "security": "reality",
                           "realitySettings": {"show": False, "target": "127.0.0.1:8443",
                                               "xver": 0, "serverNames": ["vpn.example.com"],
                                               "privateKey": priv, "shortIds": ["0123456789abcdef"],
                                               "_public_key": pub, "fingerprint": "chrome"}},
        "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"]},
    })
    json.dump(cfg, open(conf, "w"), indent=2)
    monkeypatch.setattr(xray_accounts, "XRAY_BIN", real_xray_binary)
    # the REAL binary accepts the reality config
    r = subprocess.run([real_xray_binary, "run", "-test", "-config", str(conf)], capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, f"REAL xray rejected the reality inbound: {r.stdout} {r.stderr}"
    # reality is then detected and a client can be added to it, still validated for real
    monkeypatch.setattr(xray_accounts, "XRAY_CONFIG", str(conf))
    ok, info = xray_accounts.reality_available(str(conf))
    assert ok and info["sni"] == "vpn.example.com" and info["public_key"] == pub
    ok2, d2 = xray_accounts.add_reality_client("realru1", "99999999-8888-7777-6666-555555555555",
                                               config_path=str(conf), restart=False)
    assert ok2 and "validated by xray binary" in d2, d2


def test_stock_config_has_no_reality_and_says_so():
    ok, info = xray_accounts.reality_available(XRAY_CONF)
    assert ok is False and info is None
