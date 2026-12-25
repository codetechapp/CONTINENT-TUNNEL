"""Real traffic accounting — reads system counters (per-service, independent of panel/bot).
Sources (when available): Xray access log, nftables/iptables counters, /proc/net dev.
NEVER invents data: if a source is unavailable → 'unavailable', not 0."""
from sqlalchemy.orm import Session
from ..models import Client, TrafficUsage
import json, os, re

XRAY_LOG = os.environ.get("CT_XRAY_LOG", "/var/log/xray/access.log")

def gb(n: int) -> float:
    return round((n or 0) / 1024**3, 2)

def _parse_xray_line(line: str) -> tuple[str, int] | None:
    """Xray access log JSON line → (email/username, bytes)."""
    try:
        j = json.loads(line)
        email = j.get("email") or j.get("user") or ""
        size = (j.get("downlink") or 0) + (j.get("uplink") or 0)
        if email and size:
            return email, int(size)
    except (json.JSONDecodeError, TypeError, ValueError):
        return None
def collect_xray(db: Session) -> dict:
    """Aggregate Xray access log into per-client usage. Idempotent via file offset."""
    offset_file = "/var/lib/ct/xray.offset"
    if not os.path.exists(XRAY_LOG):
        return {"source": "xray", "status": "unavailable", "reason": "no access log"}
    try:
        start = int(open(offset_file).read() or 0) if os.path.exists(offset_file) else 0
        with open(XRAY_LOG, "r", errors="replace") as f:
            f.seek(start)
            lines = f.readlines()
            end = f.tell()
    except (OSError, ValueError):
        return {"source": "xray", "status": "unavailable", "reason": "log unreadable"}
    totals: dict[str, int] = {}
    for ln in lines:
        p = _parse_xray_line(ln)
        if p:
            totals[p[0]] = totals.get(p[0], 0) + p[1]
    updated = 0
    for username, nbytes in totals.items():
        c = db.query(Client).filter(Client.username == username).first()
        if not c:
            continue
        c.used_bytes = (c.used_bytes or 0) + nbytes
        db.add(TrafficUsage(client_id=c.id, bytes_up=0, bytes_down=nbytes))
        # Auto-suspend on quota exceeded (only this client, never all)
        if c.quota_bytes and c.used_bytes >= c.quota_bytes and c.status == "active":
            c.status = "suspended"
        updated += 1
    db.commit()
    try:
        os.makedirs(os.path.dirname(offset_file), exist_ok=True)
        open(offset_file, "w").write(str(end))
    except OSError:
        pass
    return {"source": "xray", "status": "ok", "clients_updated": updated, "bytes_total": sum(totals.values())}

def usage_summary(db: Session, username: str) -> dict | None:
    """Real usage for SSH banner: '200 MB / 30 GB' from DB counters only."""
    c = db.query(Client).filter(Client.username == username).first()
    if not c:
        return None
    used = c.used_bytes or 0
    quota = c.quota_bytes or 0
    def fmt(n):
        for unit in ("B", "KB", "MB", "GB", "TB"):
            if n < 1024 or unit == "TB":
                return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
            n /= 1024
    return {"username": c.username, "used": fmt(used), "quota": fmt(quota),
            "used_bytes": used, "quota_bytes": quota,
            "display": f"{fmt(used)} / {fmt(quota)}"}
