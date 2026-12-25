"""Lock in the required port scheme (user spec + research):
SSH Payload 80, SSH WS+TLS 443, SSH direct 22, UDP-Custom 1-65535,
VMess/VLESS standard TLS 443 / NTLS 80 — and no legacy 109/8880 anywhere."""
import re, pathlib
from app.services.protocols import MATRIX, generate_credentials, build_client_uri, connection_info, validate_config

REPO = pathlib.Path(__file__).resolve().parents[2]


# --- SSH: identifiers + ports of each variant returned directly ---
def test_ssh_connection_info_ports():
    """Owner-validated SSH logic: chosen credentials, ports per connection type, NO path."""
    creds = {"username": "u1", "password": "p1", "connection_type": "all"}
    info = connection_info("SSH", "raw", None, creds)
    assert info["username"] == "u1" and info["password"] == "p1"
    assert info["port_direct"] == 22
    assert info["port_payload"] == 80
    assert info["port_ws_tls"] == 443
    assert "ws_path" not in info and "path" not in info  # SSH has NO path


def test_ssh_has_no_transport():
    ok, err = validate_config("SSH", "payload")
    assert not ok and "no 'transport'" in err, "SSH transports must be refused (validated logic)"
    ok, _ = validate_config("SSH", "raw")
    assert ok, "plain raw (no transport) is accepted for SSH"
    creds = {"username": "u1", "password": "p1", "connection_type": "payload", "domain": "d.com"}
    info = connection_info("SSH", "raw", None, creds)
    assert info["port_payload"] == 80
    assert "Upgrade: websocket" in info["payload"]


def test_ssh_uri_ports():
    """Port comes from the CHOSEN connection type: direct 22, payload 80, ws-tls 443."""
    base = {"username": "u1", "password": "p1"}
    assert build_client_uri("SSH", "d.com", 0, {**base, "connection_type": "direct"}, "raw", None).endswith("@d.com:22#CT")
    assert build_client_uri("SSH", "d.com", 0, {**base, "connection_type": "payload"}, "raw", None).endswith("@d.com:80#CT")
    assert build_client_uri("SSH", "d.com", 0, {**base, "connection_type": "ws-tls"}, "raw", None).endswith("@d.com:443#CT")


# --- VMess/VLESS standard: TLS 443 / NTLS 80 ---
def test_vmess_vless_standard_ports():
    import base64, json as _json
    for proto in ("VMess", "VLESS"):
        creds = generate_credentials(proto)
        info = connection_info(proto, "ws", "/p", creds)
        assert info["port_tls"] == 443 and info["port_ntls"] == 80, proto
        uri_tls = build_client_uri(proto, "d.com", 0, creds, "ws", "/p", "tls")
        uri_ntls = build_client_uri(proto, "d.com", 0, creds, "ws", "/p", "none")
        if proto == "VMess":
            # vmess:// carries a base64 JSON payload — decode and read the port
            assert _json.loads(base64.b64decode(uri_tls[8:]))["port"] == "443"
            assert _json.loads(base64.b64decode(uri_ntls[8:]))["port"] == "80"
        else:
            assert ":443" in uri_tls, proto
            assert ":80" in uri_ntls, proto


# --- UDP-Custom: full range 1-65535 ---
def test_udp_custom_range():
    creds = generate_credentials("UDP-Custom")
    info = connection_info("UDP-Custom", "udp", None, creds)
    assert info["port_range"] == "1-65535"
    assert info["configurable"] is True


# --- Hysteria2/TUIC UDP 443, ZiVPN 5667, WireGuard 51820 ---
def test_other_protocol_ports():
    for proto, port in (("Hysteria2", 443), ("TUIC", 443), ("ZiVPN", 5667), ("WireGuard", 51820)):
        creds = generate_credentials(proto)
        info = connection_info(proto, MATRIX[proto]["transports"][0], None, creds)
        ports = [v for k, v in info.items() if "port" in k]
        assert port in ports, f"{proto}: expected port {port}, got {info}"


# --- No legacy SSH ports 109 / 8880 announced to clients ---
def test_no_legacy_ssh_ports_in_active_code():
    # Client-facing surfaces must never announce 109 or 8880 for SSH.
    client_facing = ["menu/ssh.sh", "menu/port.sh", "module/ssh_core.py",
                     "docs/PROTOCOLS.md", "backend/app/services/protocols.py"]
    for rel in client_facing:
        text = (REPO / rel).read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"\b109\b", text), f"legacy port 109 still in {rel}"
        assert not re.search(r"\b8880\b", text), f"legacy 8880 still announced in {rel}"
    # Core plumbing: 109 banned everywhere; 8880 only as internal 127.0.0.1 bridge.
    for rel in ["core/sshws.sh", "module/nginx.conf", "docs/port_info"]:
        text = (REPO / rel).read_text(encoding="utf-8", errors="ignore")
        assert not re.search(r"\b109\b", text), f"legacy port 109 still in {rel}"
        for m in re.finditer(r"\b8880\b", text):
            ctx = text[max(0, m.start() - 20):m.end() + 40]
            assert "127.0.0.1" in ctx or "local" in ctx or "interne" in ctx, \
                f"8880 exposed publicly in {rel}: ...{ctx}..."


def test_nginx_exposes_ssh_on_80_and_443():
    conf = (REPO / "module/nginx.conf").read_text(encoding="utf-8")
    assert conf.count("location /ssh") == 2, "nginx must expose /ssh on both 80 and 443"


# --- Cycle 2: custom TLS/NTLS ports must produce correct URIs (docs/port_info) ---
def test_custom_tls_ntls_ports_uris():
    import base64, json as _json
    from app.routes.clients import _security_for_ports, _first_port
    assert _security_for_ports("2083") == "tls" and _first_port("2083") == 2083
    assert _security_for_ports("2082") == "none" and _first_port("2082") == 2082
    assert _security_for_ports("2087") == "tls"
    assert _security_for_ports("2086") == "none"
    assert _security_for_ports("443") == "tls" and _first_port("443") == 443
    assert _security_for_ports("80") == "none" and _first_port("80") == 80
    assert _security_for_ports("") == "tls" and _first_port("") == 0
    assert _security_for_ports("1-65535") == "tls" and _first_port("1-65535") == 0
    # end-to-end through the API: VLESS custom TLS 2083 -> vless://...:2083...security=tls
    from app.services.protocols import generate_credentials, build_client_uri
    creds = generate_credentials("VLESS")
    uri = build_client_uri("VLESS", "d.com", 2083, creds, "ws", "/p", "tls")
    assert ":2083" in uri and "security=tls" in uri
    uri2 = build_client_uri("VLESS", "d.com", 2082, creds, "ws", "/p", "none")
    assert ":2082" in uri2 and "security=none" in uri2
