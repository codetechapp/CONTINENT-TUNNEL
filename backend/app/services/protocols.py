"""Protocol config generation — real, per-protocol params. PATH only for ws/grpc/xhttp."""
import uuid, json, base64

# Exhaustive matrix (see docs/PROTOCOLS.md). Each entry: engine, transports, needs_path, creds.
MATRIX = {
    "VLESS": {"engine": "xray", "transports": ["raw", "xhttp", "grpc", "ws", "httpupgrade", "mkcp"], "needs_path": True, "cred": "uuid"},
    "VMess": {"engine": "xray", "transports": ["raw", "xhttp", "grpc", "ws", "httpupgrade", "mkcp"], "needs_path": True, "cred": "uuid"},
    "Trojan": {"engine": "xray", "transports": ["raw", "xhttp", "grpc", "ws", "httpupgrade", "mkcp"], "needs_path": True, "cred": "password"},
    "SOCKS": {"engine": "xray", "transports": ["raw"], "needs_path": False, "cred": "userpass"},
    "Shadowsocks": {"engine": "xray/sing-box", "transports": ["raw"], "needs_path": False, "cred": "method+password"},
    "SSH": {"engine": "ssh", "transports": ["raw", "ws", "tls"], "needs_path": True, "cred": "userpass"},  # path only if ws
    "Hysteria": {"engine": "sing-box", "transports": ["quic"], "needs_path": False, "cred": "auth"},
    "Hysteria2": {"engine": "sing-box", "transports": ["quic"], "needs_path": False, "cred": "password"},
    "TUIC": {"engine": "sing-box", "transports": ["quic"], "needs_path": False, "cred": "uuid+password"},
    "WireGuard": {"engine": "sing-box", "transports": ["udp"], "needs_path": False, "cred": "keypair"},
    "AnyTLS": {"engine": "sing-box", "transports": ["raw"], "needs_path": False, "cred": "password"},
    "ShadowTLS": {"engine": "sing-box", "transports": ["raw"], "needs_path": False, "cred": "password"},
    "Naive": {"engine": "sing-box", "transports": ["http2"], "needs_path": False, "cred": "userpass"},
    "Mieru": {"engine": "sing-box", "transports": ["raw", "udp"], "needs_path": False, "cred": "userpass"},
    "OpenVPN": {"engine": "openvpn", "transports": ["tcp", "udp"], "needs_path": False, "cred": "cert"},
    "UDP-Custom": {"engine": "udp-custom", "transports": ["udp"], "needs_path": False, "cred": "userpass"},
    "SlowDNS": {"engine": "dnstt", "transports": ["dns"], "needs_path": False, "cred": "userpass"},
    "ZiVPN": {"engine": "zivpn", "transports": ["udp"], "needs_path": False, "cred": "userpass"},
}

def generate_credentials(protocol: str) -> dict:
    spec = MATRIX.get(protocol, {})
    cred = spec.get("cred", "uuid")
    if cred == "uuid":
        return {"uuid": str(uuid.uuid4())}
    if cred == "uuid+password":
        return {"uuid": str(uuid.uuid4()), "password": uuid.uuid4().hex[:16]}
    if cred == "password":
        return {"password": uuid.uuid4().hex}
    if cred == "userpass":
        return {"username": f"u{uuid.uuid4().hex[:8]}", "password": uuid.uuid4().hex[:12]}
    if cred == "method+password":
        return {"method": "2022-blake3-aes-128-gcm", "password": base64.b64encode(uuid.uuid4().bytes).decode()}
    if cred == "keypair":
        return {"private_key": base64.b64encode(uuid.uuid4().bytes).decode(), "public_key": base64.b64encode(uuid.uuid4().bytes).decode()}
    return {"uuid": str(uuid.uuid4())}

def build_client_uri(protocol: str, domain: str, port: int, creds: dict, transport: str, path: str | None, security: str = "tls") -> str:
    """Build importable URI. PATH included only when transport needs it and a path exists."""
    use_path = path if (transport in ("ws", "httpupgrade", "grpc", "xhttp") and path) else ""
    pparam = f"&path={use_path}" if use_path else ""
    if protocol == "VLESS":
        return f"vless://{creds['uuid']}@{domain}:{port}?type={transport}&security={security}{pparam}#CT"
    if protocol == "VMess":
        obj = {"v": "2", "ps": "CT", "add": domain, "port": str(port), "id": creds["uuid"], "aid": "0", "net": transport, "path": use_path, "tls": security}
        return "vmess://" + base64.b64encode(json.dumps(obj).encode()).decode()
    if protocol == "Trojan":
        return f"trojan://{creds['password']}@{domain}:{port}?type={transport}&security={security}&path={use_path}#CT"
    if protocol == "Hysteria2":
        return f"hysteria2://{creds['password']}@{domain}:{port}?security=tls#CT"
    if protocol == "TUIC":
        return f"tuic://{creds['uuid']}:{creds['password']}@{domain}:{port}?congestion_control=bbr#CT"
    return f"{protocol.lower()}://{domain}:{port}#CT"

def connection_info(protocol: str, transport: str, path: str | None, creds: dict) -> dict:
    """Real, protocol-specific connection fields (never the same shape for all)."""
    info: dict = {"protocol": protocol, "transport": transport}
    if path and transport in ("ws", "httpupgrade", "grpc", "xhttp"):
        info["path"] = path
    if protocol in ("VLESS", "VMess"):
        info.update({"uuid": creds.get("uuid"), "security": "tls", "port_tls": 443, "port_ntls": 80,
                     "network": transport,
                     "xhttp": {"enabled": transport == "xhttp", "mode": "auto"} if transport == "xhttp" else None})
    elif protocol == "Trojan":
        info.update({"password": creds.get("password"), "security": "tls", "port": 443})
    elif protocol == "SSH":
        info.update({"username": creds.get("username"), "password": creds.get("password"),
                     "port": 443 if transport == "ws" else 22, "ws_path": path if transport == "ws" else None})
    elif protocol in ("Hysteria", "Hysteria2", "TUIC"):
        info.update({"auth": creds.get("password") or creds.get("uuid"), "port": 443, "congestion": "bbr"})
    elif protocol == "UDP-Custom":
        info.update({"username": creds.get("username"), "password": creds.get("password"), "port": 65535})
    elif protocol == "ZiVPN":
        info.update({"username": creds.get("username"), "password": creds.get("password"), "port": 5667})
    elif protocol == "Shadowsocks":
        info.update({"method": creds.get("method"), "password": creds.get("password"), "port": 443})
    elif protocol == "WireGuard":
        info.update({"private_key": creds.get("private_key"), "public_key": creds.get("public_key"), "port": 51820})
    else:
        info.update({k: v for k, v in creds.items() if v})
    # Drop None values (e.g. xhttp null)
    return {k: v for k, v in info.items() if v is not None}

def validate_config(protocol: str, transport: str) -> tuple[bool, str]:
    spec = MATRIX.get(protocol)
    if not spec:
        return False, f"Unknown protocol {protocol}"
    if transport not in spec["transports"]:
        return False, f"Transport {transport} not supported for {protocol}"
    return True, ""
