"""External endpoint provisioning for Xray configurations (§1 + §4).

WHY THIS EXISTS (real diagnosis, 2026-12-26): the installer wires nginx for the
FIXED paths only (/vless, /vmess, /trws, /ssws + gRPC — see
installer/nginx_wire.py). Xray inbounds themselves correctly listen on
127.0.0.1 because nginx terminates TLS on 80/443 and proxies to them — that is
INTENTIONAL and must not be "fixed" to 0.0.0.0.

Consequence: a configuration whose PATH is a custom value ("/vpn", "/ws", ...)
produced client links that nginx never forwarded to any inbound → the protocol
LOOKED created but did not work from an external VPN app. This module closes
that gap for real:

  ensure_endpoint(protocol, transport, path)
    1. finds (or CREATES) a real Xray inbound on 127.0.0.1 whose ws path is
       exactly the requested path (new inbounds get a free port, existing
       inbounds and their clients are never touched);
    2. wires an nginx `location <path>` proxying to that inbound in every
       server block serving the panel domain (same pattern as nginx_wire.py);
    3. backs up, validates (real `xray run -test` / `nginx -t` when present)
       and reloads — every step returns an honest detail, nothing is faked.

If the engine or nginx is not installed on this host (dev machine), the call
returns deferred=True instead of pretending the endpoint is live: the caller
knows the wiring must happen on the VPS.
"""
import json
import os
import re
import shutil
import subprocess
import time

from . import xray_accounts

XRAY_PORT_RANGE = range(14000, 16000)   # free loopback ports for new inbounds
NGINX_SITE = os.environ.get("CT_NGINX_SITE", "/etc/nginx/sites-available/ct-panel")


def _default_settings(protocol: str) -> dict:
    p = protocol.lower()
    if p == "vless":
        return {"decryption": "none", "clients": []}
    if p == "trojan":
        return {"clients": [], "udp": True}
    return {"clients": []}   # vmess / shadowsocks


def _inbound_path(ib: dict) -> str | None:
    return ((ib.get("streamSettings") or {}).get("wsSettings") or {}).get("path")


def _inbound_network(ib: dict) -> str | None:
    return (ib.get("streamSettings") or {}).get("network")


def _free_port(cfg: dict) -> int:
    used = set()
    for ib in cfg.get("inbounds", []):
        try:
            used.add(int(ib.get("port", 0)))
        except (TypeError, ValueError):
            continue
    for p in XRAY_PORT_RANGE:
        if p not in used:
            return p
    return 0


def _reload_nginx(nginx_path: str) -> str:
    """Validate + reload nginx honestly; returns a detail note."""
    if not shutil.which("nginx"):
        return "nginx config written (nginx binary not present here — reload required on the VPS)"
    try:
        r = subprocess.run(["nginx", "-t", "-c", nginx_path] if os.path.basename(nginx_path) != "nginx.conf"
                           else ["nginx", "-t"], capture_output=True, text=True, timeout=20)
        if r.returncode != 0:
            return f"nginx -t FAILED: {(r.stderr or r.stdout).strip()[:300]}"
    except Exception as e:  # noqa: BLE001
        return f"nginx -t unavailable: {e}"
    if shutil.which("systemctl"):
        try:
            r = subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, text=True, timeout=20)
            if r.returncode == 0:
                return "nginx config valid and reloaded"
            return f"nginx -t OK but systemctl reload failed: {(r.stderr or r.stdout).strip()[:200]}"
        except Exception as e:  # noqa: BLE001
            return f"nginx -t OK, reload unavailable: {e}"
    return "nginx -t OK (reload not available on this host)"


def _wire_nginx(path: str, port: int, transport: str, domain: str | None,
                nginx_path: str | None = None) -> tuple:
    """Insert `location <path>` into every server block serving the domain.
    Returns (ok, detail). Backup + rollback on any failure."""
    site = nginx_path or NGINX_SITE
    if not os.path.exists(site):
        return True, f"deferred: nginx site {site} not present on this host (wire it on the VPS)"
    try:
        with open(site, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        return False, f"cannot read nginx site: {e}"
    if re.search(rf"location\s+{re.escape(path)}\s*\{{", text):
        return True, f"nginx already proxies {path}"
    if transport == "grpc":
        loc = f"    location {path} {{\n        grpc_pass grpc://127.0.0.1:{port};\n    }}\n"
    elif transport == "xhttp":
        # XHTTP uses plain POST requests (no WebSocket Upgrade) — never the
        # `if ($http_upgrade ...)` guard, which would 404 every XHTTP client.
        loc = (f"    location {path} {{\n"
               f"        proxy_pass http://127.0.0.1:{port};\n"
               f"        proxy_http_version 1.1;\n"
               f"        proxy_set_header Host $host;\n"
               f"        proxy_set_header X-Real-IP $remote_addr;\n"
               f"        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
               f"    }}\n")
    else:  # ws / httpupgrade — same pattern as installer/nginx_wire.py
        loc = (f"    location {path} {{\n"
               f"        if ($http_upgrade != \"websocket\") {{ return 404; }}\n"
               f"        proxy_redirect off;\n"
               f"        proxy_pass http://127.0.0.1:{port};\n"
               f"        proxy_http_version 1.1;\n"
               f"        proxy_set_header Upgrade $http_upgrade;\n"
               f"        proxy_set_header Connection $connection_upgrade;\n"
               f"        proxy_set_header Host $host;\n"
               f"        proxy_set_header X-Real-IP $remote_addr;\n"
               f"        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;\n"
               f"    }}\n")
    # server blocks: those serving the domain (or any block when no domain is set)
    blocks = []
    for m in re.finditer(r"^server\s*\{", text, re.M):
        depth, i = 0, m.start()
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    if domain is None or domain in text[m.start():i + 1]:
                        blocks.append((m.start(), i + 1))
                    break
            i += 1
    if not blocks:
        return False, f"no nginx server block found for domain {domain or '(any)'} in {site}"
    bak = f"{site}.bak-ct-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        shutil.copy2(site, bak)
    except OSError as e:
        return False, f"nginx backup failed: {e}"
    out = text
    for start, end in reversed(blocks):
        block = out[start:end]
        if re.search(r"return\s+30[1278]\b", block) and "proxy_pass" not in block and "location" not in block:
            continue  # certbot redirect-only block
        m = re.search(r"^\s*location\s+/\s*\{", block, re.M)
        at = m.start() if m else block.rfind("}")
        block = block[:at] + loc + block[at:]
        out = out[:start] + block + out[end:]
    try:
        with open(site, "w", encoding="utf-8") as f:
            f.write(out)
    except OSError as e:
        shutil.copy2(bak, site)
        return False, f"nginx write failed: {e}"
    note = _reload_nginx(site)
    if note.startswith("nginx -t FAILED"):
        shutil.copy2(bak, site)  # real rollback — invalid nginx config never kept
        return False, f"{note} — original nginx config restored"
    return True, f"nginx {path} -> 127.0.0.1:{port} wired ({note})"


def ensure_endpoint(protocol: str, transport: str, path: str,
                    config_path: str | None = None, nginx_path: str | None = None,
                    domain: str | None = None, restart: bool = True) -> tuple:
    """Ensure a REAL external endpoint for (protocol, transport, path).

    Returns (ok, detail, port, deferred). port=None when deferred (no engine
    here). Never touches existing inbounds: a missing path gets a NEW inbound
    on a free loopback port, so other configurations keep working unchanged.
    """
    if not path or not path.startswith("/") or any(c.isspace() for c in path):
        return False, f"Invalid PATH '{path}' (must start with /, no spaces)", None, False
    if transport not in ("ws", "xhttp", "grpc", "httpupgrade"):
        return False, f"Endpoint provisioning supports ws/xhttp/grpc, not '{transport}'", None, False
    xpath = config_path or xray_accounts.XRAY_CONFIG
    if not os.path.exists(xpath):
        # Dev machine / not installed here: honest deferral, never fake success.
        return True, f"deferred: Xray config {xpath} not present on this host", None, True
    cfg, err = xray_accounts._load(xpath)
    if err:
        return False, err, None, False
    inbounds = cfg.get("inbounds", [])
    # 1) an inbound already serving EXACTLY this protocol+transport+path?
    ib = None
    for cand in inbounds:
        if (cand.get("protocol", "").lower() == protocol.lower()
                and _inbound_network(cand) == ("ws" if transport == "httpupgrade" else transport)):
            if transport in ("ws", "httpupgrade") and _inbound_path(cand) == path:
                ib = cand
                break
            if transport == "xhttp":
                ib = cand   # XHTTP inbounds have no path setting — one per protocol is enough
                break
            if transport == "grpc":
                svc = ((cand.get("streamSettings") or {}).get("grpcSettings") or {}).get("serviceName")
                if svc == path.lstrip("/"):
                    ib = cand
                    break
    created = False
    if ib is None:
        port = _free_port(cfg)
        if not port:
            return False, "no free port in 14000-15999 for a new inbound", None, False
        net = "ws" if transport == "httpupgrade" else transport
        stream = {"network": net}
        if net == "ws":
            stream["wsSettings"] = {"path": path}
        elif net == "grpc":
            stream["grpcSettings"] = {"serviceName": path.lstrip("/")}
        else:
            stream["xhttpSettings"] = {}
        ib = {"listen": "127.0.0.1", "port": port, "protocol": protocol.lower(),
              "settings": _default_settings(protocol), "streamSettings": stream,
              "tag": f"ct-{protocol.lower()}-{port}"}
        okb, bak = xray_accounts._backup(xpath)
        if not okb:
            return False, bak, None, False
        inbounds.append(ib)
        cfg["inbounds"] = inbounds
        okw, ew = xray_accounts._atomic_write(xpath, cfg)
        if not okw:
            return False, ew, None, False
        okv, ev = xray_accounts._validate_config(xpath)
        if not okv:
            shutil.copy2(bak, xpath)  # real rollback
            return False, f"{ev} — original Xray config restored", None, False
        if restart:
            xray_accounts._restart_xray()
        created = True
    port = int(ib.get("port", 0))
    # 2) nginx location for this exact path (external entry point on 80/443)
    ok_n, note_n = _wire_nginx(path, port, transport, domain, nginx_path)
    if not ok_n:
        return False, f"endpoint inbound ready on port {port} but nginx wiring failed: {note_n}", port, False
    action = "created inbound" if created else "reused inbound"
    return True, f"{protocol}/{transport} {path}: {action} on 127.0.0.1:{port}; {note_n}", port, False
