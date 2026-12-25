"""System routes — real host information + root terminal login (validated
'root_only' decision, 2026-12-25: root on 127.0.0.1 with the local secret maps
to the super-admin account; Linux protections are never disabled)."""
import hashlib
import os

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, Session as DBSession
from ..auth import create_token
from ..services.audit import audit
from ..services.systeminfo import (services_status, engine_status, disk_usage,
                                   uptime_str, dns_check, cert_info, tail_log, VERSION)
from ..services.protocol_grants import ALL_PROTOCOLS
from ..config import get_settings
from ..errors import safe_http_error, is_local_terminal_request
from .users import current_user

router = APIRouter()


@router.get("/overview")
def overview(actor: User = Depends(current_user)):
    s = get_settings()
    return {"version": VERSION, "domain": s.panel_domain, "uptime": uptime_str(),
            "disk": disk_usage(), "services": services_status(),
            "engines": engine_status()}


@router.get("/logs/{unit}")
def logs(unit: str, req: Request, actor: User = Depends(current_user)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    allowed = {"continent-backend", "ct-bot", "xray", "nginx", "udp-custom", "zivpn", "ssh"}
    if unit not in allowed:
        raise HTTPException(400, "Unknown service")
    r = tail_log(unit)
    if not is_local_terminal_request(req):
        raise safe_http_error(403, "permission",
            "Raw service logs are available only in the VPS terminal.",
            r.get("log") or r.get("error") or "log unavailable", req)
    if not r["ok"]:
        raise HTTPException(400, f"Logs unavailable: {r['error']}")
    return r


@router.get("/domain-check")
def domain_check(actor: User = Depends(current_user)):
    s = get_settings()
    d = s.panel_domain
    return {"dns": dns_check(d), "certificate": cert_info(d),
            "note": "Real checks executed now — failures are reported, never simulated (§14)."}


@router.get("/protocols")
def all_protocols(actor: User = Depends(current_user)):
    return {"protocols": ALL_PROTOCOLS}


def _local_secret_hash() -> str:
    """sha256 hex of the root-only local secret, written by the installer."""
    try:
        with open(os.environ.get("CT_LOCAL_SECRET_HASH_FILE", "/etc/ct/local.secret.hash")) as f:
            return f.read().strip()
    except OSError:
        return ""


@router.post("/root-login")
def root_login(req: Request, db: Session = Depends(get_db)):
    """Terminal root access (validated 'root_only' decision): root reads
    /etc/ct/local.secret (0600 root) and presents it from 127.0.0.1 — the
    session maps to the super-admin account. Refused anywhere else, always
    audit-logged, and Linux access protections are untouched."""
    ip = req.client.host if req.client else ""
    if ip not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "Terminal login is only reachable from the VPS itself")
    # .strip(): shells/headers never carry the trailing newline of the file
    secret = (req.headers.get("X-CT-Local-Secret") or "").strip()
    stored = _local_secret_hash()
    if not stored or not secret:
        raise HTTPException(403, "Local terminal secret not configured — run: cd /root/CONTINENT-TUNNEL && ./installer/install.sh (it repairs it)")
    # Real VPS incident 2026-12-25: the installer hashed the file content WITH
    # its trailing newline (sha256sum) but the terminal sends the secret WITHOUT
    # it ($(cat) strips) → 'Invalid local secret' 100% of the time. Both forms
    # are accepted so ALREADY-INSTALLED VPSs are repaired without any manual step.
    h = hashlib.sha256(secret.encode()).hexdigest()
    h_nl = hashlib.sha256((secret + "\n").encode()).hexdigest()
    if h != stored and h_nl != stored:
        audit(db, None, "terminal.root_login_denied", "system", "", "{}", ip)
        raise HTTPException(403, "Invalid local secret")
    sa = db.query(User).filter(User.role == "super_admin", User.status == "active").first()
    if not sa:
        raise HTTPException(500, "No active super admin — finish the installer first")
    import uuid
    from datetime import datetime, timezone, timedelta
    jti = str(uuid.uuid4())
    exp = datetime.now(timezone.utc) + timedelta(minutes=get_settings().jwt_expire_minutes * 8)
    db.add(DBSession(user_id=sa.id, jti=jti, expires_at=exp))
    db.commit()
    audit(db, sa.id, "terminal.root_login", "system", "", '{"via":"local_secret"}', ip)
    return {"access_token": create_token(sa.id, jti), "token_type": "bearer",
            "role": sa.role, "username": sa.username}
