"""Client management — every action real, permission-checked, audit-logged, validated."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from datetime import datetime, timezone, timedelta
from ..database import get_db
from ..models import Client, VpnConfig, User, TrafficUsage
from ..services.durations import check_create_duration, check_renewal
from ..services.quotas import allocate, release
from ..services.protocols import (generate_credentials, build_client_uri, validate_config, connection_info,
                                   validate_client_fields, ssh_connection_card)
from ..services import engines
from ..services.audit import audit
from ..config import get_settings
from .. import security
from ..validation import check_username, check_days, check_gb, ValidationError
from .users import current_user

router = APIRouter()

class CreateClientIn(BaseModel):
    username: str = Field(max_length=128)
    config_id: str = Field(max_length=36)
    days: int = 30
    quota_gb: int = 50
    # Per-protocol fields (validated logic, SSH first): the CREATOR chooses the
    # credentials the protocol needs — never a universal form.
    password: str | None = Field(default=None, max_length=128)
    connection_type: str | None = Field(default=None, max_length=16)
    # transport/path are accepted ONLY to be REFUSED explicitly for protocols
    # that must not have them (owner requirement: no misplaced fields, ever).
    transport: str | None = Field(default=None, max_length=32)
    path: str | None = Field(default=None, max_length=255)

class QuotaIn(BaseModel):
    quota_gb: int

def _own_or_super(actor: User, owner_id: str) -> bool:
    return actor.role == "super_admin" or actor.id == owner_id

# TLS ports per docs/port_info convention (standard + custom)
TLS_PORTS = {"443", "2053", "2083", "2087", "2081", "8443"}

def _security_for_ports(ports: str | None) -> str:
    parts = [x for x in (ports or "").replace(" ", "").split(",") if x]
    concrete = [x for x in parts if x.isdigit()]  # ranges like 1-65535 don't determine security
    if not concrete or any(x in TLS_PORTS for x in concrete):
        return "tls"
    return "none"

def _first_port(ports: str | None) -> int:
    for x in (ports or "").replace(" ", "").split(","):
        if x.isdigit() and 1 <= int(x) <= 65535:
            return int(x)
    return 0  # 0 = standard convention inside build_client_uri

def _get_client_scoped(db: Session, actor: User, client_id: str) -> Client:
    c = db.query(Client).filter(Client.id == client_id).first()
    if not c:
        raise HTTPException(404, "Client not found")
    # Branch isolation: only creator or super admin
    if not _own_or_super(actor, c.created_by):
        raise HTTPException(403, "Not in your branch")
    return c

@router.post("/")
def create_client(body: CreateClientIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    cfg = db.query(VpnConfig).filter(VpnConfig.id == body.config_id).first()
    if not cfg:
        raise HTTPException(404, "Config not found")

    if cfg.protocol == "SSH":
        return _create_ssh_client(body, cfg, req, actor, db)

    try:
        username = check_username(body.username)
        check_days(body.days)
        quota_gb = check_gb(body.quota_gb) or 0
    except ValidationError as e:
        raise HTTPException(400, str(e))
    if db.query(Client).filter(Client.username == username).first():
        raise HTTPException(400, "Username already exists")
    ok, err = check_create_duration(actor.role, body.days)
    if not ok:
        raise HTTPException(400, err)
    quota_bytes = quota_gb * 1024**3
    if actor.role != "super_admin":
        ok2, err2 = allocate(db, actor, quota_bytes)
        if not ok2:
            raise HTTPException(400, err2)
    creds = generate_credentials(cfg.protocol)
    cred_enc = security.encrypt(creds.get("password", creds.get("uuid", "")))
    # userpass protocols (SOCKS, UDP-Custom, ZiVPN...): store the username encrypted too
    user_enc = security.encrypt(creds["username"]) if creds.get("username") else None
    c = Client(username=username, config_id=cfg.id, created_by=actor.id,
               cred_uuid=creds.get("uuid"), cred_password_enc=cred_enc,
               cred_username_enc=user_enc,
               quota_bytes=quota_bytes, expires_at=datetime.now(timezone.utc) + timedelta(days=body.days))
    db.add(c)
    db.commit()
    audit(db, actor.id, "client.create", "client", c.id, f'{{"username":"{username}","quota_gb":{quota_gb}}}', req.client.host if req.client else "")
    domain = get_settings().panel_domain or "panel.local"
    uri = build_client_uri(cfg.protocol, domain, _first_port(cfg.ports), creds, cfg.transport, cfg.path,
                           security=_security_for_ports(cfg.ports))
    return {"id": c.id, "username": c.username, "uri": uri, "expires_at": c.expires_at.isoformat(),
            "quota_bytes": c.quota_bytes, "used_bytes": 0}


def _create_ssh_client(body: CreateClientIn, cfg: VpnConfig, req: Request, actor: User, db: Session):
    """SSH — owner-validated logic (2026-12-25): the CREATOR types username+password
    and the connection type (direct 22 / payload 80 / ws-tls 443 / all). Real system
    provisioning, duplicate refusal centralized here for ALL three interfaces,
    transactional: a failed engine leaves NOTHING half-created."""
    fields, err = validate_client_fields("SSH", {
        "username": body.username, "password": body.password,
        "connection_type": body.connection_type,
        "transport": body.transport, "path": body.path,
    })
    if err:
        raise HTTPException(400, err)
    username = fields["username"]; password = fields["password"]; ctype = fields["connection_type"]
    try:
        check_days(body.days)
        quota_gb = check_gb(body.quota_gb) or 0
    except ValidationError as e:
        raise HTTPException(400, str(e))
    # Centralized duplicate refusal — panel first, then the REAL VPS passwd base.
    if db.query(Client).filter(Client.username == username).first():
        raise HTTPException(400, f"Username '{username}' already exists in the panel — choose another one")
    if engines.ssh_system_user_exists(username):
        raise HTTPException(400, f"Username '{username}' already exists on this VPS (system user) — choose another one")
    ok, err = check_create_duration(actor.role, body.days)
    if not ok:
        raise HTTPException(400, err)
    quota_bytes = quota_gb * 1024**3
    if actor.role != "super_admin":
        ok2, err2 = allocate(db, actor, quota_bytes)
        if not ok2:
            raise HTTPException(400, err2)
    # 1) real system provisioning FIRST — if it fails, quota is released and nothing is stored
    ok_eng, detail = engines.provision_ssh_user(username, password, body.days)
    if not ok_eng:
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise HTTPException(400, f"SSH engine: {detail} — client NOT created, quota released")
    # 2) kernel traffic accounting for this user (validated method; honest when unavailable)
    acc_ok, acc_detail = engines.ensure_ssh_accounting(username)
    # 3) DB row — the VPN username IS the client username (one identifier everywhere)
    c = Client(username=username, config_id=cfg.id, created_by=actor.id,
               cred_password_enc=security.encrypt(password), cred_username_enc=None,
               connection_type=ctype,
               quota_bytes=quota_bytes, expires_at=datetime.now(timezone.utc) + timedelta(days=body.days))
    try:
        db.add(c)
        db.commit()
    except Exception:
        db.rollback()
        engines.delete_ssh_user(username)  # rollback the system user too — no half-accounts
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise HTTPException(500, "Database error — client NOT created, system user rolled back, quota released")
    audit(db, actor.id, "client.create", "client", c.id,
          f'{{"username":"{username}","protocol":"SSH","connection_type":"{ctype}","quota_gb":{quota_gb}}}',
          req.client.host if req.client else "")
    domain = get_settings().panel_domain or "panel.local"
    uri = build_client_uri("SSH", domain, 0, {"username": username, "password": password, "connection_type": ctype}, "", None)
    card = ssh_connection_card(domain, username, password, ctype, c.expires_at.isoformat(), quota_gb)
    out = {"id": c.id, "username": c.username, "uri": uri, "expires_at": c.expires_at.isoformat(),
           "quota_bytes": c.quota_bytes, "used_bytes": 0, "account": card,
           "engine": detail,
           "traffic_accounting": acc_detail if acc_ok else f"unavailable: {acc_detail}"}
    return out

@router.get("/")
def list_clients(q: str = "", config: str = "", creator: str = "", status: str = "",
                 sort: str = "expiry", page: int = 1, per: int = 20,
                 actor: User = Depends(current_user), db: Session = Depends(get_db)):
    page = max(1, page); per = min(max(1, per), 100)
    query = db.query(Client)
    if actor.role != "super_admin":
        query = query.filter(Client.created_by == actor.id)  # own clients only
    if q:
        query = query.filter(Client.username.ilike(f"%{q}%"))
    if status:
        query = query.filter(Client.status == status)
    if creator and actor.role == "super_admin":
        query = query.filter(Client.created_by == creator)
    total = query.count()
    if sort == "username":
        query = query.order_by(Client.username)
    else:
        query = query.order_by(Client.expires_at)
    items = query.offset((page - 1) * per).limit(per).all()
    out = []
    for c in items:
        cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
        creator_u = db.query(User).filter(User.id == c.created_by).first()
        used = c.used_bytes or 0
        out.append({
            "id": c.id, "username": c.username,
            "config": cfg.name if cfg else "—",
            "status": _effective_status(c),
            "quota_bytes": c.quota_bytes or 0, "used_bytes": used,
            "remaining_bytes": max(0, (c.quota_bytes or 0) - used),
            "expires_at": c.expires_at.isoformat() if c.expires_at else None,
            "created_by": c.created_by, "creator": creator_u.username if creator_u else "—",
            "created_at": c.created_at.isoformat() if c.created_at else None,
        })
    return {"total": total, "page": page, "per": per, "items": out}

def _effective_status(c: Client) -> str:
    if c.status == "suspended":
        return "suspended"
    if c.expires_at:
        exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=timezone.utc)
        if exp < datetime.now(timezone.utc):
            return "expired"
    return c.status

def _ssh_engine_user(c: Client, cfg) -> str | None:
    """System username backing this client (SSH engine only).
    Validated logic: the VPN username IS the client username (new clients);
    legacy clients with a generated system user keep working via cred_username_enc."""
    if not engines.is_ssh_engine(cfg):
        return None
    if c.cred_username_enc:
        try:
            return security.decrypt(c.cred_username_enc)
        except ValueError:
            return None
    return c.username

def _engine_action(c: Client, db: Session, action, *args):
    """Run a real engine action for SSH clients; report honestly, never fake success."""
    cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
    user = _ssh_engine_user(c, cfg)
    if not user:
        return None
    ok_eng, detail = action(user, *args)
    return detail if ok_eng else f"engine_warning: {detail}"

@router.get("/{client_id}")
def get_client(client_id: str, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
    used = c.used_bytes or 0
    return {"id": c.id, "username": c.username, "config": cfg.name if cfg else "—",
            "status": _effective_status(c), "quota_bytes": c.quota_bytes or 0,
            "used_bytes": used, "remaining_bytes": max(0, (c.quota_bytes or 0) - used),
            "expires_at": c.expires_at.isoformat() if c.expires_at else None,
            "created_by": c.created_by}

@router.get("/{client_id}/credentials")
def get_credentials(client_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """VPN credentials: authorized roles only, encrypted-at-rest values decrypted,
    every consultation audit-logged. Panel passwords never returned (not stored recoverably)."""
    c = _get_client_scoped(db, actor, client_id)
    if actor.role == "client":
        raise HTTPException(403, "Forbidden")
    cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
    creds = {"uuid": c.cred_uuid}
    if c.cred_password_enc:
        try:
            creds["password"] = security.decrypt(c.cred_password_enc)
        except ValueError:
            creds["password"] = None
    if c.cred_username_enc:
        try:
            creds["username"] = security.decrypt(c.cred_username_enc)
        except ValueError:
            creds["username"] = None
    elif cfg and cfg.protocol == "SSH":
        creds["username"] = c.username
    if cfg and cfg.protocol == "SSH":
        creds["connection_type"] = getattr(c, "connection_type", None) or "all"
        creds["domain"] = get_settings().panel_domain or "panel.local"
    info = connection_info(cfg.protocol, cfg.transport, cfg.path, creds) if cfg else {}
    audit(db, actor.id, "client.credentials.view", "client", c.id, "{}", req.client.host if req.client else "")
    return {"username": c.username, "protocol": cfg.protocol if cfg else None,
            "transport": cfg.transport if cfg else None, "credentials": info,
            "note": "Consultation logged. Panel passwords are never recoverable (bcrypt only)."}

@router.post("/{client_id}/suspend")
def suspend_client(client_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    c.status = "suspended"; db.commit()
    eng = _engine_action(c, db, engines.suspend_ssh_user)
    audit(db, actor.id, "client.suspend", "client", c.id, "{}", req.client.host if req.client else "")
    out = {"ok": True, "status": "suspended"}
    if eng is not None:
        out["engine"] = eng
    return out

@router.post("/{client_id}/resume")
def resume_client(client_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    c.status = "active"; db.commit()
    eng = _engine_action(c, db, engines.resume_ssh_user)
    audit(db, actor.id, "client.resume", "client", c.id, "{}", req.client.host if req.client else "")
    out = {"ok": True, "status": "active"}
    if eng is not None:
        out["engine"] = eng
    return out

@router.delete("/{client_id}")
def delete_client(client_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    eng = _engine_action(c, db, engines.delete_ssh_user)
    # Release quota back to creator (atomic guard against negative)
    if actor.role != "super_admin":
        release(db, actor, c.quota_bytes or 0)
    db.delete(c); db.commit()
    audit(db, actor.id, "client.delete", "client", client_id, "{}", req.client.host if req.client else "")
    out = {"ok": True}
    if eng is not None:
        out["engine"] = eng
    return out

@router.patch("/{client_id}/quota")
def edit_quota(client_id: str, body: QuotaIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    try:
        new_gb = check_gb(body.quota_gb) or 0
    except ValidationError as e:
        raise HTTPException(400, str(e))
    new_bytes = new_gb * 1024**3
    old_bytes = c.quota_bytes or 0
    delta = new_bytes - old_bytes
    if delta > 0 and actor.role != "super_admin":
        ok, err = allocate(db, actor, delta)
        if not ok:
            raise HTTPException(400, err)
    elif delta < 0 and actor.role != "super_admin":
        release(db, actor, -delta)
    c.quota_bytes = new_bytes; db.commit()
    audit(db, actor.id, "client.quota", "client", c.id, f'{{"quota_gb":{new_gb}}}', req.client.host if req.client else "")
    return {"ok": True, "quota_bytes": new_bytes}

@router.post("/{client_id}/renew")
def renew(client_id: str, days: int, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    try:
        check_days(days)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    ok, err = check_renewal(actor.role, c.expires_at, days, c.created_by == actor.id or actor.role == "super_admin")
    if not ok:
        raise HTTPException(400, err)
    now = datetime.now(timezone.utc)
    base = c.expires_at
    if base and (base.tzinfo is None or base < now):
        base = now
    c.expires_at = (base or now) + timedelta(days=days)
    c.status = "active"
    db.commit()
    eng = _engine_action(c, db, engines.set_ssh_expiry, c.expires_at)
    audit(db, actor.id, "client.renew", "client", c.id, f'{{"days":{days}}}', req.client.host if req.client else "")
    out = {"ok": True, "expires_at": c.expires_at.isoformat()}
    if eng is not None:
        out["engine"] = eng
    return out
