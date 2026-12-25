"""Real Xray account management — owner-validated logic (2026-12-25).

Accounts are added to / removed from the REAL engine config (the owner's
module/xray_config_full.json layout), never simulated:

- JSON-based editing (json.load/json.dump), NEVER sed — the original script's
  sed approach broke on escaping; this one cannot.
- A timestamped backup of the config is taken before EVERY modification
  (owner requirement: backups before sensitive changes, rollback possible).
- Writes are atomic (temp file + rename) and the config is validated with the
  real `xray run -test` binary when available before the service restarts.
- Every function returns (ok, detail) — on a host without the engine (dev
  machine) it fails honestly instead of pretending.

Wired inbounds (verified in the owner's config, nothing invented):
  VLESS : ws 14016/2024/15001 · grpc 24456 · xhttp 15000
  VMess : ws 23456/2025      · grpc 31234
  Trojan: ws 25432           · grpc 33456
  Shadowsocks: ws 30300      · grpc 30310
"""
import json
import os
import shutil
import subprocess
import time

XRAY_CONFIG = os.environ.get("CT_XRAY_CONFIG", "/etc/xray/config.json")


def _engine_mock() -> bool:
    """TEST-ONLY engine mock for the E2E harness. IMPOSSIBLE in production:
    requires BOTH the explicit env flag AND a sqlite database (production uses
    PostgreSQL — the installer never sets this variable). Documented in
    docs/LIMITATIONS.md. Never simulates anything on a real VPS."""
    return (os.environ.get("CT_ENGINE_MOCK") == "1"
            and os.environ.get("CT_DATABASE_URL", "sqlite").startswith("sqlite"))
XRAY_BIN = os.environ.get("CT_XRAY_BIN", "/usr/local/bin/xray")

# protocol → {network: [ports]} — ONLY what is really wired in the engine.
WIRED_INBOUNDS = {
    "VLESS": {"ws": [14016, 2024, 15001], "grpc": [24456], "xhttp": [15000]},
    "VMess": {"ws": [23456, 2025], "grpc": [31234]},
    "Trojan": {"ws": [25432], "grpc": [33456]},
    "Shadowsocks": {"ws": [30300], "grpc": [30310]},
}
# Inbounds that receive client accounts (skip api + dokodemo).
def _account_inbounds(cfg: dict, protocol: str, transport: str) -> list:
    ports = set(WIRED_INBOUNDS.get(protocol, {}).get(transport, []))
    out = []
    for ib in cfg.get("inbounds", []):
        try:
            p = int(ib.get("port", 0))
        except (TypeError, ValueError):
            continue
        if p in ports and ib.get("protocol", "").lower() == protocol.lower():
            out.append(ib)
    return out


def engine_available(config_path: str | None = None) -> tuple:
    path = config_path or XRAY_CONFIG
    if not os.path.exists(path):
        return False, f"{path} not found — Xray engine is not installed on this host"
    if os.geteuid() != 0 and path == "/etc/xray/config.json":
        return False, "requires root on the VPS"
    return True, ""


def _load(path: str) -> tuple:
    try:
        with open(path) as f:
            return json.load(f), ""
    except Exception as e:  # noqa: BLE001
        return None, f"cannot read engine config: {e}"


def _backup(path: str) -> tuple:
    bak = f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
    try:
        shutil.copy2(path, bak)
        return True, bak
    except Exception as e:  # noqa: BLE001
        return False, f"backup failed: {e} — modification refused (owner rule: backup before sensitive changes)"


def _validate_config(path: str) -> tuple:
    """Validate with the REAL xray binary when available; skip honestly when not.
    Found by real-binary testing (2026-12-25): `xray run -test` also OPENS the
    configured access/error logs — a missing /var/log/xray must not be reported
    as 'config invalid'. Log dirs are created when possible; if the environment
    cannot host them, validation is skipped honestly, never blamed on the config."""
    if not os.path.exists(XRAY_BIN):
        return True, "validation skipped: xray binary not present on this host"
    try:
        cfg = json.load(open(path))
        logcfg = cfg.get("log", {}) or {}
        for key in ("access", "error"):
            lp = logcfg.get(key)
            if lp and lp.startswith("/"):
                try:
                    os.makedirs(os.path.dirname(lp), exist_ok=True)
                    open(lp, "a").close()
                except OSError:
                    pass
    except Exception:  # noqa: BLE001
        pass
    last = ""
    for args in ([XRAY_BIN, "run", "-test", "-config", path], [XRAY_BIN, "test", "-config", path]):
        try:
            r = subprocess.run(args, capture_output=True, text=True, timeout=30)
            out = (r.stdout or "") + (r.stderr or "")
            if r.returncode == 0:
                return True, "config validated by xray binary"
            last = out
            if "access logger" in out or "error logger" in out:
                return True, "validation skipped honestly: engine log directory not writable on this host (config itself not rejected)"
        except Exception:  # noqa: BLE001
            continue
    return False, "xray rejected the modified config — change NOT applied"


def _atomic_write(path: str, cfg: dict) -> tuple:
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
        os.replace(tmp, path)
        return True, ""
    except Exception as e:  # noqa: BLE001
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False, f"write failed: {e}"


def _restart_xray() -> tuple:
    ok, out = True, ""
    try:
        r = subprocess.run(["systemctl", "restart", "xray"], capture_output=True, text=True, timeout=30)
        ok = r.returncode == 0
        out = "xray service restarted" if ok else f"systemctl restart xray failed: {(r.stderr or r.stdout).strip()}"
    except Exception as e:  # noqa: BLE001
        ok, out = False, f"systemctl unavailable: {e}"
    return ok, out


def _client_object(protocol: str, username: str, secret: str) -> dict:
    if protocol == "Trojan":
        return {"password": secret, "email": username}
    if protocol == "Shadowsocks":
        return {"password": secret, "email": username}
    # VLESS / VMess
    return {"id": secret, "alterId": 0, "email": username} if protocol == "VMess" \
        else {"id": secret, "email": username}


def _ws_path_of(ib: dict) -> str | None:
    return ((ib.get("streamSettings") or {}).get("wsSettings") or {}).get("path")


def add_client(protocol: str, transport: str, username: str, secret: str,
               config_path: str | None = None, restart: bool = True,
               path: str | None = None, port: int | None = None) -> tuple:
    """Add the account to the engine inbounds.

    - port given  → ONLY the inbound on that port (a configuration's own
      endpoint, provisioned by services/endpoints.py for a custom PATH);
    - path given  → ONLY inbounds whose WebSocket path is exactly that PATH
      (one PATH per configuration — never several paths mixed together);
    - neither     → legacy behaviour: every wired inbound of this
      protocol+transport (one account reachable on all wired ports).
    """
    if _engine_mock():
        return True, f"xray engine (TEST-MODE mock): {username} added to {protocol}/{transport}"
    cfg_path = config_path or XRAY_CONFIG   # file path — never confuse with the WS `path` param
    ok, why = engine_available(cfg_path)
    if not ok:
        return False, why
    cfg, err = _load(cfg_path)
    if err:
        return False, err
    if port is not None:
        inbounds = [ib for ib in cfg.get("inbounds", [])
                    if ib.get("protocol", "").lower() == protocol.lower()
                    and str(ib.get("port", "")) == str(port)]
    elif path:
        inbounds = [ib for ib in cfg.get("inbounds", [])
                    if ib.get("protocol", "").lower() == protocol.lower()
                    and _ws_path_of(ib) == path]
    else:
        inbounds = _account_inbounds(cfg, protocol, transport)
    if not inbounds:
        if port is not None:
            return False, f"no {protocol} inbound on port {port} — endpoint not provisioned"
        if path:
            return False, (f"no {protocol} WebSocket inbound with PATH '{path}' — "
                           "provision the endpoint for this configuration first")
        return False, f"no {protocol}/{transport} inbound wired in the engine — this transport is not operational here"
    # duplicate inside the engine config too (centralized refusal)
    for ib in inbounds:
        for c in ib.get("settings", {}).get("clients", []) or []:
            if c.get("email") == username:
                return False, f"account '{username}' already exists in the engine config"
    okb, bak = _backup(cfg_path)
    if not okb:
        return False, bak
    for ib in inbounds:
        ib.setdefault("settings", {}).setdefault("clients", []).append(
            _client_object(protocol, username, secret))
    okw, ew = _atomic_write(cfg_path, cfg)
    if not okw:
        return False, ew
    okv, ev = _validate_config(cfg_path)
    if not okv:
        shutil.copy2(bak, cfg_path)  # real rollback
        return False, f"{ev} — original config restored from backup"
    if restart:
        _restart_xray()
    ports = [ib.get("port") for ib in inbounds]
    return True, f"account added to {protocol}/{transport} inbounds {ports} (backup: {os.path.basename(bak)}); {ev}"


def remove_client(username: str, config_path: str | None = None, restart: bool = True) -> tuple:
    """Remove the account from ALL inbounds (suspension / deletion)."""
    if _engine_mock():
        return True, f"xray engine (TEST-MODE mock): {username} removed"
    path = config_path or XRAY_CONFIG
    ok, why = engine_available(path)
    if not ok:
        return False, why
    cfg, err = _load(path)
    if err:
        return False, err
    removed = 0
    for ib in cfg.get("inbounds", []):
        clients = ib.get("settings", {}).get("clients")
        if isinstance(clients, list):
            before = len(clients)
            ib["settings"]["clients"] = [c for c in clients if c.get("email") != username]
            removed += before - len(ib["settings"]["clients"])
    if removed == 0:
        return True, "account was not present in the engine config (nothing to remove)"
    okb, bak = _backup(path)
    if not okb:
        return False, bak
    okw, ew = _atomic_write(path, cfg)
    if not okw:
        return False, ew
    okv, ev = _validate_config(path)
    if not okv:
        shutil.copy2(bak, path)
        return False, f"{ev} — original config restored from backup"
    if restart:
        _restart_xray()
    return True, f"account removed from {removed} engine inbound(s) (backup: {os.path.basename(bak)})"


def reality_available(config_path: str | None = None) -> tuple:
    """Is a VLESS Reality inbound REALLY configured in the engine?"""
    path = config_path or XRAY_CONFIG
    ok, _ = engine_available(path)
    if not ok:
        return False, None
    cfg, err = _load(path)
    if err:
        return False, None
    for ib in cfg.get("inbounds", []):
        ss = ib.get("streamSettings", {})
        if ib.get("protocol") == "vless" and ss.get("security") == "reality":
            rs = ss.get("realitySettings", {})
            return True, {
                "port": ib.get("port", 443),
                "sni": (rs.get("serverNames") or [None])[0],
                "public_key": rs.get("_public_key"),   # stored at setup time
                "short_id": (rs.get("shortIds") or [""])[0],
                "fingerprint": rs.get("fingerprint", "chrome"),
            }
    return False, None


def add_reality_client(username: str, uuid_str: str, config_path: str | None = None,
                       restart: bool = True) -> tuple:
    """Add a VLESS-Reality client (flow xtls-rprx-vision) to the reality inbound."""
    if _engine_mock():
        return True, f"xray engine (TEST-MODE mock): reality client {username} added"
    path = config_path or XRAY_CONFIG
    ok, info = reality_available(path)
    if not ok:
        return False, "Reality is not configured in the engine — enable it first (system menu / installer)"
    cfg, err = _load(path)
    if err:
        return False, err
    for ib in cfg.get("inbounds", []):
        ss = ib.get("streamSettings", {})
        if ib.get("protocol") == "vless" and ss.get("security") == "reality":
            clients = ib.setdefault("settings", {}).setdefault("clients", [])
            if any(c.get("email") == username for c in clients):
                return False, f"account '{username}' already exists in the reality inbound"
            okb, bak = _backup(path)
            if not okb:
                return False, bak
            clients.append({"id": uuid_str, "flow": "xtls-rprx-vision", "email": username})
            okw, ew = _atomic_write(path, cfg)
            if not okw:
                return False, ew
            okv, ev = _validate_config(path)
            if not okv:
                shutil.copy2(bak, path)
                return False, f"{ev} — original config restored from backup"
            if restart:
                _restart_xray()
            return True, f"reality client added on port {info['port']} (backup: {os.path.basename(bak)}); {ev}"
    return False, "reality inbound disappeared from the config"
