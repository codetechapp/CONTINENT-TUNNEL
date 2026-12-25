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
import logging
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid

from . import xray_accounts

log = logging.getLogger("ct")


def _incident() -> str:
    """Short incident reference: full technical details go to the private
    backend logs, API callers only ever see this reference."""
    return "CT-" + uuid.uuid4().hex[:8].upper()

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


def _nginx_test_args(nginx_path: str, enabled_dirs=None):
    """Build the CORRECT nginx validation command for an edited file.

    Real bug fixed (VPS 2026-12-26): the previous code ran
    `nginx -t -c /etc/nginx/sites-available/ct-panel`, i.e. it parsed a SITE
    file as the MAIN configuration. The installer writes a `map` block at line
    1 of that file, and `map` is only allowed inside `http {}` →
    `[emerg] "map" directive is not allowed here ...:1`.

    - If the file is the main config, or is linked into sites-enabled/conf.d
      (the installer's layout), the ONLY meaningful check is `nginx -t` on the
      full active configuration — which includes the edited site.
    - Otherwise the file is validated inside a minimal wrapper
      (`events{} http{ include <file>; }`) so `map` and `server` are parsed in
      their allowed contexts, and we honestly report that the file still has
      to be linked and reloaded on the VPS.
    Returns (args, mode, tmpdir_or_None).
    """
    if os.path.basename(nginx_path) == "nginx.conf":
        return ["nginx", "-t"], "main", None
    real = os.path.realpath(nginx_path)
    for d in (enabled_dirs if enabled_dirs is not None
              else ["/etc/nginx/sites-enabled", "/etc/nginx/conf.d"]):
        try:
            for name in os.listdir(d):
                if os.path.realpath(os.path.join(d, name)) == real:
                    return ["nginx", "-t"], "main", None
        except OSError:
            pass
    tmp = tempfile.mkdtemp(prefix="ct-nginx-test-")
    wrapper = os.path.join(tmp, "nginx.conf")
    with open(wrapper, "w", encoding="utf-8") as f:
        f.write(f"pid {tmp}/nginx.pid;\nerror_log stderr;\nevents {{}}\n"
                f"http {{\n    include {nginx_path};\n}}\n")
    return ["nginx", "-t", "-c", wrapper, "-p", tmp], "wrapper", tmp


def _reload_nginx(nginx_path: str, enabled_dirs=None) -> tuple:
    """Validate + reload nginx honestly. Returns (ok, note).

    Raw nginx output (paths, directives, commands) is logged ONLY in the
    private backend logs under an incident reference; callers receive a safe
    note with that reference — never raw technical output.
    """
    if not shutil.which("nginx"):
        return False, "deferred: nginx binary not present on this host; config written but not validated or reloaded"
    args, mode, tmp = _nginx_test_args(nginx_path, enabled_dirs)
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=20)
    except Exception as e:  # noqa: BLE001
        inc = _incident()
        log.error("INCIDENT %s nginx -t unavailable args=%s exc=%r", inc, args, e)
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
        return False, f"nginx validation could not run (incident {inc})"
    if tmp:
        shutil.rmtree(tmp, ignore_errors=True)
    if r.returncode != 0:
        inc = _incident()
        log.error("INCIDENT %s nginx -t FAILED args=%s output=%s", inc, args,
                  (r.stderr or r.stdout)[-2000:])
        return False, f"nginx configuration check failed (incident {inc})"
    if mode == "wrapper":
        return False, ("deferred: nginx syntax is valid for the edited file, but the site is not "
                       "enabled in sites-enabled/conf.d; link it and reload nginx on the VPS")
    if shutil.which("systemctl"):
        try:
            r = subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, text=True, timeout=20)
            if r.returncode == 0:
                return True, "nginx configuration valid and reloaded"
            inc = _incident()
            log.error("INCIDENT %s systemctl reload nginx failed: %s", inc, (r.stderr or r.stdout)[-500:])
            return False, f"nginx configuration valid but reload failed (incident {inc})"
        except Exception as e:  # noqa: BLE001
            inc = _incident()
            log.error("INCIDENT %s nginx reload unavailable exc=%r", inc, e)
            return False, f"nginx reload unavailable (incident {inc})"
    return False, "deferred: nginx configuration is valid but systemctl is unavailable; reload required on the VPS"


def _wire_nginx(path: str, port: int, transport: str, domain: str | None,
                nginx_path: str | None = None) -> tuple:
    """Insert `location <path>` into every server block serving the domain.
    Returns (ok, detail). Backup + rollback on any failure."""
    site = nginx_path or NGINX_SITE
    if not os.path.exists(site):
        return False, f"deferred: nginx site {site} not present on this host (wire it on the VPS)"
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
    reload_result = _reload_nginx(site)
    # Accept the legacy string result as well as the new (ok, note) pair. This
    # keeps older installers/tests and third-party callers compatible, while
    # still treating an explicit nginx failure as a rollback trigger.
    if isinstance(reload_result, tuple):
        ok_n, note = reload_result
    else:
        note = str(reload_result)
        ok_n = not (note.startswith("nginx -t FAILED") or note.startswith("deferred:")
                    or "FAILED" in note or "not present here" in note)
    if not ok_n:
        shutil.copy2(bak, site)  # real rollback — invalid nginx config never kept
        return False, f"{note} — original nginx config restored"
    return True, f"nginx {path} -> 127.0.0.1:{port} wired ({note})"


def ensure_endpoint(protocol: str, transport: str, path: str,
                    config_path: str | None = None, nginx_path: str | None = None,
                    domain: str | None = None, restart: bool = True) -> tuple:
    """Ensure a REAL external endpoint for (protocol, transport, path).

    Returns (ok, detail, port, deferred). port=None when no inbound could be
    provisioned; a deferred nginx result may retain the inbound port for
    diagnosis. Never touches existing inbounds: a missing path gets a NEW
    inbound on a free loopback port, so other configurations keep working
    unchanged.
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
        deferred = note_n.startswith("deferred:")
        return False, f"endpoint inbound ready on port {port} but nginx wiring failed: {note_n}", port, deferred
    action = "created inbound" if created else "reused inbound"
    return True, f"{protocol}/{transport} {path}: {action} on 127.0.0.1:{port}; {note_n}", port, False
