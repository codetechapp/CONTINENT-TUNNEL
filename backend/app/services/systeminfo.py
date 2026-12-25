"""Real system information — every value probed from the host, honestly.

systemctl, sockets, disk, DNS resolution, TLS certificate: all REAL checks.
When something cannot be checked (dev machine without systemd, no network),
the answer says 'unavailable' with the reason — never a pretended success (§14).
"""
import os
import shutil
import socket
import ssl
import subprocess
from datetime import datetime, timezone

from ..errors import safe_error_payload

VERSION = "2.2.0"

# services the platform manages (real unit names on the VPS)
CT_SERVICES = ["continent-backend", "ct-bot", "nginx", "xray", "ssh", "dropbear", "udp-custom", "zivpn"]


def _run(cmd: list, timeout: int = 5) -> tuple:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode == 0, (r.stdout or r.stderr).strip()
    except FileNotFoundError:
        return False, "command not available on this host"
    except Exception as e:  # noqa: BLE001
        return False, str(e)


def service_status(name: str) -> dict:
    ok, out = _run(["systemctl", "is-active", name])
    known = {"active", "inactive", "failed", "activating", "deactivating", "unknown"}
    if not out:
        return {"name": name, "status": "unknown"}
    if out in known:  # systemctl uses a nonzero code for some valid states
        return {"name": name, "status": out}
    if "not available" in out or "command not" in out:
        # Expected development-host limitation, not an incident to spam logs.
        return {"name": name, "status": "unavailable",
                "detail": "Service status is unavailable on this host"}
    # Do not forward systemctl error text or an unknown raw status to a web
    # interface. The terminal can still use tail_log for private diagnostics.
    safe = safe_error_payload("unexpected", "Service status is unavailable.", out)
    return {"name": name, "status": "unavailable", "detail": safe["error"],
            "error_code": safe["error_code"], "incident_id": safe["incident_id"]}


def services_status() -> list:
    return [service_status(s) for s in CT_SERVICES]


def engine_status() -> dict:
    """Real presence of each engine on THIS host (files + services), honest."""
    checks = {
        "SSH":            (["systemctl", "is-active", "ssh"], None),
        "Dropbear":       (["systemctl", "is-active", "dropbear"], None),
        "SSH WS":         (["systemctl", "is-active", "ws-dropbear"], "/usr/local/bin/ws-dropbear"),
        "UDP Gateway":    (None, "/usr/local/bin/badvpn-udpgw"),
        "UDP-Custom":     (["systemctl", "is-active", "udp-custom"], None),
        "ZiVPN":          (["systemctl", "is-active", "zivpn"], "/etc/zivpn/config.json"),
        "VLESS":          (["systemctl", "is-active", "xray"], "/etc/xray/config.json"),
        "VMess":          (["systemctl", "is-active", "xray"], "/etc/xray/config.json"),
        "Trojan":         (["systemctl", "is-active", "xray"], "/etc/xray/config.json"),
        "Shadowsocks":    (["systemctl", "is-active", "xray"], "/etc/xray/config.json"),
        "SlowDNS":        (None, "/etc/slowdns"),
        "Hysteria":       (None, "/usr/local/bin/hysteria"),
        "Hysteria2":      (["systemctl", "is-active", "hysteria-server"], "/usr/local/bin/hysteria"),
        "TUIC":           (None, "/usr/local/bin/tuic"),
        "WireGuard":      (None, "/etc/wireguard/wg0.conf"),
        "OpenVPN":        (None, "/etc/openvpn/server.conf"),
    }
    out = {}
    for proto, (svc, path) in checks.items():
        svc_state = None
        if svc:
            ok, o = _run(svc)
            svc_state = o if "not available" not in o else None
        path_ok = os.path.exists(path) if path else None
        if svc_state == "active" or (svc_state is None and path_ok):
            state = "installed"
        elif svc_state in ("inactive", "failed") or (path_ok is False):
            state = "not-installed"
        elif svc_state is None and path is None:
            state = "unknown"
        else:
            state = "not-installed" if path_ok is False else "unknown"
        out[proto] = state
    return out


def disk_usage() -> dict:
    try:
        u = shutil.disk_usage("/")
        return {"total_gb": round(u.total / 1024**3, 1), "used_gb": round(u.used / 1024**3, 1),
                "free_gb": round(u.free / 1024**3, 1)}
    except OSError as e:
        safe = safe_error_payload("unexpected", "Disk usage is unavailable.", e)
        return {"error": safe["error"], "error_code": safe["error_code"],
                "incident_id": safe["incident_id"]}


def uptime_str() -> str:
    try:
        with open("/proc/uptime") as f:
            secs = float(f.read().split()[0])
        d, rem = divmod(int(secs), 86400)
        h, rem = divmod(rem, 3600)
        m, _ = divmod(rem, 60)
        return f"{d}d {h}h {m}m"
    except OSError:
        return "unavailable"


def dns_check(domain: str) -> dict:
    """REAL DNS resolution of the domain + comparison with this server's IP (§14)."""
    result = {"domain": domain, "resolves": False, "addresses": [], "server_ip": None, "points_here": None}
    try:
        infos = socket.getaddrinfo(domain, 443, proto=socket.IPPROTO_TCP)
        result["addresses"] = sorted({i[4][0] for i in infos if i[4][0]})
        result["resolves"] = bool(result["addresses"])
    except socket.gaierror as e:
        safe = safe_error_payload("dns", "DNS resolution failed.", e)
        result["error"] = safe["error"]
        result["error_code"] = safe["error_code"]
        result["incident_id"] = safe["incident_id"]
        return result
    # server public IP: cached file written by the installer, else outgoing socket trick (local, no external service)
    ip = None
    try:
        ip = open("/etc/ct/ipv4").read().strip()
    except OSError:
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("192.0.2.1", 53))  # no packet sent — just picks the outbound interface
            ip = s.getsockname()[0]
            s.close()
        except OSError:
            ip = None
    result["server_ip"] = ip
    if result["resolves"] and ip:
        result["points_here"] = ip in result["addresses"]
    return result


def cert_info(domain: str) -> dict:
    """REAL TLS certificate fetched from the domain itself (§14, honest failures)."""
    try:
        ctx = ssl.create_default_context()
        with socket.create_connection((domain, 443), timeout=6) as sock:
            with ctx.wrap_socket(sock, server_hostname=domain) as ssock:
                cert = ssock.getpeercert()
        not_after = cert.get("notAfter")
        expires = datetime.strptime(not_after, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
        days = (expires - datetime.now(timezone.utc)).days
        return {"valid": True, "issuer": dict(x[0] for x in cert.get("issuer", ())).get("organizationName", "?"),
                "expires_at": expires.isoformat(), "days_left": days}
    except Exception as e:  # noqa: BLE001
        safe = safe_error_payload("tls", "The TLS certificate could not be checked.", e)
        return {"valid": False, "error": safe["error"],
                "error_code": safe["error_code"], "incident_id": safe["incident_id"]}


def tail_log(unit: str, lines: int = 50) -> dict:
    ok, out = _run(["journalctl", "-u", unit, "-n", str(lines), "--no-pager"], timeout=8)
    if not ok:
        return {"ok": False, "error": out}
    return {"ok": True, "log": out[-8000:]}
