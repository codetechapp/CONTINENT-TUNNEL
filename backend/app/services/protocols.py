"""Protocol config generation — real, per-protocol params. PATH only for ws/grpc/xhttp."""
import uuid, json, base64

# Exhaustive matrix (see docs/PROTOCOLS.md). Each entry: engine, transports, needs_path, creds.
MATRIX = {
    "VLESS": {"engine": "xray", "transports": ["raw", "xhttp", "grpc", "ws", "httpupgrade", "mkcp"], "needs_path": True, "cred": "uuid"},
    "VMess": {"engine": "xray", "transports": ["raw", "xhttp", "grpc", "ws", "httpupgrade", "mkcp"], "needs_path": True, "cred": "uuid"},
    "Trojan": {"engine": "xray", "transports": ["raw", "xhttp", "grpc", "ws", "httpupgrade", "mkcp"], "needs_path": True, "cred": "password"},
    "SOCKS": {"engine": "xray", "transports": ["raw"], "needs_path": False, "cred": "userpass"},
    "Shadowsocks": {"engine": "xray/sing-box", "transports": ["raw"], "needs_path": False, "cred": "method+password"},
    "SSH": {"engine": "ssh", "connection_types": ["direct", "payload", "ws-tls", "all"], "needs_path": False, "cred": "chosen-userpass"},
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
    """Build importable URI. PATH included only when transport needs it and a path exists.
    Standard port convention: TLS → 443, NTLS (none) → 80."""
    use_path = path if (transport in ("ws", "httpupgrade", "grpc", "xhttp") and path) else ""
    pparam = f"&path={use_path}" if use_path else ""
    # Convention: caller may pass port=0 to mean "use standard for this security"
    if not port:
        port = 443 if security == "tls" else 80
    if protocol == "VLESS":
        return f"vless://{creds['uuid']}@{domain}:{port}?type={transport}&security={security}{pparam}#CT"
    if protocol == "VMess":
        obj = {"v": "2", "ps": "CT", "add": domain, "port": str(port), "id": creds["uuid"], "aid": "0", "net": transport, "path": use_path, "tls": security}
        return "vmess://" + base64.b64encode(json.dumps(obj).encode()).decode()
    if protocol == "Trojan":
        return f"trojan://{creds['password']}@{domain}:{port}?type={transport}&security={security}&path={use_path}#CT"
    if protocol == "SSH":
        # Validated SSH logic: port comes from the CHOSEN connection type —
        # direct 22, payload 80, ws-tls 443 ('all' → direct 22 for the URI).
        ctype = creds.get("connection_type") or "all"
        ssh_port = {"payload": 80, "ws-tls": 443}.get(ctype, 22)
        return f"ssh://{creds.get('username')}:{creds.get('password')}@{domain}:{ssh_port}#CT"
    if protocol == "Hysteria2":
        return f"hysteria2://{creds['password']}@{domain}:{port or 443}?security=tls#CT"
    if protocol == "TUIC":
        return f"tuic://{creds['uuid']}:{creds['password']}@{domain}:{port or 443}?congestion_control=bbr#CT"
    if protocol == "UDP-Custom":
        return f"udp-custom://{domain}:{port or 65535}?user={creds.get('username','')}#CT"
    if protocol == "ZiVPN":
        return f"zivpn://{domain}:{port or 5667}?user={creds.get('username','')}#CT"
    return f"{protocol.lower()}://{domain}:{port}#CT"

def connection_info(protocol: str, transport: str, path: str | None, creds: dict) -> dict:
    """Real, protocol-specific connection fields (never the same shape for all)."""
    if protocol == "SSH":
        # Validated SSH logic: NO transport, NO path — a clean connection card with
        # the real ports per connection type and the ready-to-use payload line.
        ctype = creds.get("connection_type") or "all"
        info = {"protocol": "SSH", "username": creds.get("username"),
                "password": creds.get("password"), "connection_type": ctype,
                "port_direct": 22, "port_payload": 80, "port_ws_tls": 443}
        if ctype in ("payload", "ws-tls", "all"):
            dom = creds.get("domain", "HOST")
            info["payload"] = f"GET / HTTP/1.1[crlf]Host: {dom}[crlf]Upgrade: websocket[crlf][crlf]"
        return {k: v for k, v in info.items() if v is not None}
    info: dict = {"protocol": protocol, "transport": transport}
    if path and transport in ("ws", "httpupgrade", "grpc", "xhttp"):
        info["path"] = path
    if protocol in ("VLESS", "VMess"):
        info.update({"uuid": creds.get("uuid"), "security": "tls", "port_tls": 443, "port_ntls": 80,
                     "network": transport,
                     "xhttp": {"enabled": transport == "xhttp", "mode": "auto"} if transport == "xhttp" else None})
    elif protocol == "Trojan":
        info.update({"password": creds.get("password"), "security": "tls", "port": 443})
    elif protocol in ("Hysteria", "Hysteria2", "TUIC"):
        # QUIC/UDP: Hysteria2 & TUIC default UDP 443 (cannot share — different ports if both)
        info.update({"auth": creds.get("password") or creds.get("uuid"), "port_udp": 443, "congestion": "bbr"})
    elif protocol == "UDP-Custom":
        # Full range, configurable and verified (65535 allowed but not imposed)
        info.update({"username": creds.get("username"), "password": creds.get("password"),
                     "port_range": "1-65535", "port": 65535, "configurable": True})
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
    if protocol == "SSH":
        # Validated SSH logic: SSH has NO transport (and never a PATH).
        if transport not in ("", "raw", None):
            return False, "SSH has no 'transport' — choose a connection type instead (direct/payload/ws-tls)"
        return True, ""
    if transport not in spec.get("transports", []):
        return False, f"Transport {transport} not supported for {protocol}"
    return True, ""


# ── Per-protocol form fields — the SINGLE source of truth for the three UIs ──
# (terminal, web panel, Telegram bot all fetch these via /api/protocols/fields).
# "validated: true" = logic confirmed by the owner. Others are PROPOSALS built
# from the engine documentation and the original script — they are NOT offered
# for client creation until the owner validates them one by one (his method).
PROTOCOL_FIELDS = {
    "SSH": {"validated": True, "fields": [
        {"name": "username", "label": "Username", "type": "text", "required": True,
         "help": "3-32 chars, lowercase letters/digits/._- (real Linux user created on the VPS)"},
        {"name": "password", "label": "Password", "type": "text", "required": True,
         "help": "4-64 chars, no spaces and no ':'"},
        {"name": "connection_type", "label": "Connection type", "type": "choice",
         "choices": ["all", "direct", "payload", "ws-tls"], "default": "all", "required": True,
         "help": "direct=22 · payload=80 (HTTP injector) · ws-tls=443 · all=the three"},
        {"name": "days", "label": "Duration (days)", "type": "int", "min": 1, "max": 3650, "default": 30},
        {"name": "quota_gb", "label": "Quota (GB)", "type": "int", "min": 0, "max": 1000000, "default": 50},
    ]},
    # ── Owner-validated logic (2026-12-25): ONLY the transports really wired
    # in the engine are ever offered — verified in module/xray_config_full.json.
    "VLESS": {"validated": True, "fields": [
        {"name": "username", "label": "Username", "type": "text", "required": True},
        {"name": "transport", "label": "Transport", "type": "choice", "options": ["ws", "grpc", "xhttp"], "required": True,
         "help": "really wired transports only — reality appears ONLY when configured in the engine"},
        {"name": "security", "label": "Security", "type": "choice", "choices": ["tls", "none"], "default": "tls",
         "help": "ws only: tls=443 · none=80"},
        {"name": "path", "label": "PATH", "type": "text", "required": False, "help": "ONLY for ws/xhttp — gRPC has no PATH"},
        {"name": "sni", "label": "SNI", "type": "text", "required": False},
        {"name": "days", "label": "Duration (days)", "type": "int", "min": 1, "max": 3650, "default": 30},
        {"name": "quota_gb", "label": "Quota (GB)", "type": "int", "min": 0, "max": 1000000, "default": 50},
    ]},
    "VMess": {"validated": True, "fields": [
        {"name": "username", "label": "Username", "type": "text", "required": True},
        {"name": "transport", "label": "Transport", "type": "choice", "options": ["ws", "grpc"], "required": True},
        {"name": "security", "label": "Security", "type": "choice", "choices": ["tls", "none"], "default": "tls",
         "help": "ws only: tls=443 · none=80"},
        {"name": "path", "label": "PATH", "type": "text", "required": False, "help": "ONLY for ws — gRPC has no PATH"},
        {"name": "sni", "label": "SNI", "type": "text", "required": False},
        {"name": "days", "label": "Duration (days)", "type": "int", "min": 1, "max": 3650, "default": 30},
        {"name": "quota_gb", "label": "Quota (GB)", "type": "int", "min": 0, "max": 1000000, "default": 50},
    ]},
    "Trojan": {"validated": True, "fields": [
        {"name": "username", "label": "Username", "type": "text", "required": True},
        {"name": "password", "label": "Password", "type": "generated_or_chosen", "required": False,
         "help": "leave empty to generate, or choose (4-64 chars, no space or colon)"},
        {"name": "transport", "label": "Transport", "type": "choice", "options": ["ws", "grpc"], "required": True},
        {"name": "path", "label": "PATH", "type": "text", "required": False, "help": "ONLY for ws — gRPC has no PATH"},
        {"name": "sni", "label": "SNI", "type": "text", "required": False},
        {"name": "days", "label": "Duration (days)", "type": "int", "min": 1, "max": 3650, "default": 30},
        {"name": "quota_gb", "label": "Quota (GB)", "type": "int", "min": 0, "max": 1000000, "default": 50},
    ]},
    "UDP-Custom": {"validated": True, "fields": [
        {"name": "username", "label": "Username", "type": "text", "required": True,
         "help": "same identifiers as SSH — UDP Custom authenticates against the real system accounts"},
        {"name": "password", "label": "Password", "type": "text", "required": True,
         "help": "4-64 chars, no spaces and no ':'"},
        {"name": "days", "label": "Duration (days)", "type": "int", "min": 1, "max": 3650, "default": 30},
        {"name": "quota_gb", "label": "Quota (GB)", "type": "int", "min": 0, "max": 1000000, "default": 50,
         "help": "traffic note: this engine version has no reliable per-user measurement — documented, never simulated"},
    ]},
    "ZiVPN": {"validated": True, "fields": [
        {"name": "username", "label": "Username", "type": "text", "required": True,
         "help": "label of the account in the panel and in /etc/zivpn/user.txt"},
        {"name": "password", "label": "Password", "type": "text", "required": True,
         "help": "must be GLOBALLY unique — it IS the engine authentication key (port UDP 5667)"},
        {"name": "days", "label": "Duration (days)", "type": "int", "min": 1, "max": 3650, "default": 30},
        {"name": "quota_gb", "label": "Quota (GB)", "type": "int", "min": 0, "max": 1000000, "default": 50,
         "help": "traffic note: this engine version has no reliable per-user measurement — documented, never simulated"},
    ]},
}


def validate_client_fields(protocol: str, data: dict) -> tuple[dict, str]:
    """Central server-side validation of client-creation fields, per protocol.
    Returns (clean_fields, error). Owner-validated logic (2026-12-25):
    SSH, UDP-Custom, ZiVPN, VLESS, VMess, Trojan."""
    from ..validation import check_vpn_username, check_ssh_password, ValidationError
    if protocol == "SSH":
        if data.get("transport"):
            return {}, "SSH has no 'transport' field — choose a connection type (direct/payload/ws-tls)"
        if data.get("path"):
            return {}, "SSH has no 'PATH' field — that field belongs to ws/grpc/xhttp protocols"
        try:
            username = check_vpn_username(data.get("username") or "", system=True)
            password = check_ssh_password(data.get("password") or "")
        except ValidationError as e:
            return {}, str(e)
        ctype = data.get("connection_type") or "all"
        if ctype not in ("all", "direct", "payload", "ws-tls"):
            return {}, "Connection type must be one of: all, direct, payload, ws-tls"
        return {"username": username, "password": password, "connection_type": ctype}, ""
    if protocol == "UDP-Custom":
        # Validated: UDP Custom shares the SSH system accounts — same strict rules.
        if data.get("transport") or data.get("path"):
            return {}, "UDP-Custom has no 'transport' and no 'PATH' fields"
        try:
            username = check_vpn_username(data.get("username") or "", system=True)
            password = check_ssh_password(data.get("password") or "")
        except ValidationError as e:
            return {}, str(e)
        return {"username": username, "password": password}, ""
    if protocol == "ZiVPN":
        if data.get("transport") or data.get("path"):
            return {}, "ZiVPN has no 'transport' and no 'PATH' fields"
        try:
            username = check_vpn_username(data.get("username") or "", system=False)
            password = check_ssh_password(data.get("password") or "")
        except ValidationError as e:
            return {}, str(e)
        return {"username": username, "password": password}, ""
    if protocol in ("VLESS", "VMess", "Trojan"):
        return _validate_xray_fields(protocol, data)
    return dict(data), ""  # remaining protocols: validated progressively


# Transports REALLY wired in the owner's engine config (verified in
# module/xray_config_full.json): nothing else is ever offered.
XRAY_TRANSPORTS_WIRED = {
    "VLESS": ["ws", "grpc", "xhttp"],   # xhttp inbound 15000 exists for VLESS only
    "VMess": ["ws", "grpc"],
    "Trojan": ["ws", "grpc"],
}

def _validate_xray_fields(protocol: str, data: dict) -> tuple[dict, str]:
    from ..validation import check_vpn_username, ValidationError
    try:
        username = check_vpn_username(data.get("username") or "", system=False)
    except ValidationError as e:
        return {}, str(e)
    chosen_password = None
    if protocol == "Trojan" and data.get("password"):
        from ..validation import check_ssh_password as _cp
        try:
            chosen_password = _cp(data["password"])
        except ValidationError as e:
            return {}, str(e)
    transport = data.get("transport") or "ws"  # wired standard default when omitted
    wired = list(XRAY_TRANSPORTS_WIRED[protocol])
    if protocol == "VLESS" and data.get("_reality_available"):
        wired.append("reality")  # offered ONLY when the Reality inbound is really configured
    if transport not in wired:
        return {}, f"Transport for {protocol} must be one of: {', '.join(wired)} (only what is really wired in the engine)"
    out = {"username": username, "transport": transport}
    if chosen_password:
        out["password"] = chosen_password
    if transport == "reality":
        out["security"] = "reality"
        out["sni"] = (data.get("sni") or "").strip() or None
        return out, ""
    if transport == "ws":
        security = data.get("security") or "tls"
        if security not in ("tls", "none"):
            return {}, "Security for ws must be 'tls' (443) or 'none' (80)"
        out["security"] = security
        path = (data.get("path") or "").strip() or None
        if path is not None:
            if not path.startswith("/") or " " in path or len(path) > 255:
                return {}, "PATH must start with / and contain no spaces"
        out["path"] = path
        out["sni"] = (data.get("sni") or "").strip() or None
        return out, ""
    if transport == "xhttp":
        out["security"] = "tls"
        path = (data.get("path") or "").strip() or None
        if path is not None and (not path.startswith("/") or " " in path):
            return {}, "PATH must start with / and contain no spaces"
        out["path"] = path
        out["sni"] = (data.get("sni") or "").strip() or None
        return out, ""
    # grpc — TLS on 443, serviceName fixed by the engine, no PATH field at all
    if data.get("path"):
        return {}, f"gRPC has no 'PATH' field — the serviceName is fixed by the engine ({protocol.lower()}-grpc)"
    out["security"] = "tls"
    out["sni"] = (data.get("sni") or "").strip() or None
    return out, ""


def ssh_connection_card(domain: str, username: str, password: str, connection_type: str,
                        expires: str | None, quota_gb: int) -> dict:
    """Clean, readable SSH account card — what the creator needs to give the client."""
    ports = {"direct": 22, "payload": 80, "ws-tls": 443}
    card = {"protocol": "SSH", "username": username, "password": password,
            "connection_type": connection_type, "expires": expires, "quota_gb": quota_gb}
    if connection_type == "all":
        card["connections"] = {t: f"{domain}:{p}" for t, p in ports.items()}
    else:
        card["connection"] = f"{domain}:{ports[connection_type]}"
    if connection_type in ("payload", "ws-tls", "all"):
        card["payload"] = f"GET / HTTP/1.1[crlf]Host: {domain}[crlf]Upgrade: websocket[crlf][crlf]"
    return card
