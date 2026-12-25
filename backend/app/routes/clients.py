"""Client management — every action real, permission-checked, audit-logged, validated."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from datetime import datetime, timezone, timedelta
from ..database import get_db
from ..models import Client, VpnConfig, User, TrafficUsage, Node
from ..services.durations import check_create_duration, check_renewal
from ..services.quotas import allocate, release
from ..services.protocols import (generate_credentials, build_client_uri, validate_config, connection_info,
                                   validate_client_fields, ssh_connection_card)
from ..services import xray_accounts
from ..services.protocol_grants import protocol_allowed
from ..services.nodes import resolve_node, protocol_available_on
import uuid as _uuid
from ..services import engines
from ..services.audit import audit
from ..config import get_settings
from ..errors import safe_http_error, new_incident, is_technical_detail
from .. import security
from ..validation import check_username, check_days, check_gb, check_path, ValidationError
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
    security: str | None = Field(default=None, max_length=16)
    sni: str | None = Field(default=None, max_length=255)
    # transport/path are accepted ONLY to be REFUSED explicitly for protocols
    # that must not have them (owner requirement: no misplaced fields, ever).
    transport: str | None = Field(default=None, max_length=32)
    path: str | None = Field(default=None, max_length=255)
    node_id: str | None = Field(default=None, max_length=36)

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

    # §5/§12 — ATTRIBUTION IS ENFORCED HERE, not only hidden in menus: a
    # non-super-admin may create clients ONLY on configurations assigned to
    # their own account. Panel, terminal and Telegram all call this same route,
    # so an attribution removed anywhere stops working everywhere immediately.
    if actor.role != "super_admin":
        from ..models import Assignment
        if not db.query(Assignment).filter(Assignment.config_id == cfg.id,
                                           Assignment.user_id == actor.id).first():
            raise HTTPException(403, f"Configuration '{cfg.name}' is not assigned to your account — "
                                     "ask the super administrator")

    # §5.2/5.3 — for Xray protocols the PATH is defined EXCLUSIVELY in the
    # configuration (super admin). A client request may repeat the same value
    # for compatibility, but can never forge a different one. SSH/UDP-Custom/
    # ZiVPN keep their own explicit "no PATH" validation below.
    if cfg.protocol in ("VLESS", "VMess", "Trojan") and body.path is not None:
        try:
            sent_path = check_path(body.path)
        except ValidationError as e:
            raise HTTPException(400, str(e))
        if sent_path != cfg.path:
            raise HTTPException(403, "The PATH is managed by the super administrator in the "
                                     "configuration — it cannot be changed when creating a client")

    # §5 — protocol authorization (server-side, same rule for every interface)
    if not protocol_allowed(db, actor, cfg.protocol):
        raise HTTPException(403, f"You are not authorized to create {cfg.protocol} clients — ask the super administrator")
    # §6 — node authorization + protocol availability on the node
    node, nerr = resolve_node(db, actor, body.node_id)
    if nerr:
        raise HTTPException(403 if "not authorized" in nerr else 400, nerr)
    if not protocol_available_on(node, cfg.protocol):
        raise HTTPException(400, f"Protocol {cfg.protocol} is not available on node '{node.name}'")
    if node.kind != "local":
        # Honest, documented limit: remote provisioning needs an agent that this
        # build does not include — never pretend a client was created elsewhere.
        raise HTTPException(400, f"Provisioning on external node '{node.name}' is not available in this build — "
                                 "documented limitation (docs/LIMITATIONS.md). Create on the local VPS node.")
    if cfg.protocol == "SSH":
        return _create_ssh_client(body, cfg, req, actor, db)
    if cfg.protocol == "UDP-Custom":
        return _create_udp_custom_client(body, cfg, req, actor, db)
    if cfg.protocol == "ZiVPN":
        return _create_zivpn_client(body, cfg, req, actor, db)
    if cfg.protocol in ("VLESS", "VMess", "Trojan"):
        return _create_xray_client(body, cfg, req, actor, db)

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
               cred_username_enc=user_enc, node_id=_node_id_of(db, actor, body),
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
        raise _engine_create_error("SSH", detail, req)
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
        node = db.query(Node).filter(Node.id == c.node_id).first() if c.node_id else None
        used = c.used_bytes or 0
        out.append({
            "id": c.id, "username": c.username,
            "config": cfg.name if cfg else "—",
            "protocol": cfg.protocol if cfg else "—",
            "node": node.name if node else "Local VPS",
            "status": _effective_status(c),
            "quota_bytes": c.quota_bytes or 0, "used_bytes": used,
            "remaining_bytes": max(0, (c.quota_bytes or 0) - used),
            "expires_at": c.expires_at.isoformat() if c.expires_at else None,
            "created_by": c.created_by, "creator": creator_u.username if creator_u else "—",
            "creator_role": creator_u.role if creator_u else None,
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

def _client_secret(c: Client) -> str | None:
    if not c.cred_password_enc:
        return None
    try:
        return security.decrypt(c.cred_password_enc)
    except ValueError:
        return None


def _engine_create_error(protocol: str, detail, req: Request) -> HTTPException:
    """Safe creation failure. Known high-level causes may be shown; all other
    engine output is private. Keep the historical explicit NOT-created wording
    so every interface can report a failed transaction unambiguously."""
    # Only the high-level permission category is allowed in an interface
    # message; no host, path, command or other VPS detail is copied through.
    reason = "requires root" if "requires root" in str(detail).lower() else ""
    friendly = f"The {protocol} engine could not create the account"
    if reason:
        friendly += f" — {reason}"
    friendly += ". The client was NOT created and the quota was released."
    return safe_http_error(400, "protocol", friendly, detail, req)


def _engine_warning(detail) -> str:
    """Safe engine warning: technical detail goes to the private logs only."""
    import logging
    inc = new_incident()
    logging.getLogger("ct").error("INCIDENT %s category=protocol engine_warning technical=%s", inc, detail)
    return f"engine_warning: the engine could not complete the operation (incident {inc}); details are in the backend logs"


def _engine_failed(result) -> bool:
    return isinstance(result, str) and result.startswith("engine_warning:")


def _raise_engine_warning(result, req: Request, operation: str):
    """Turn an engine warning into a real failed API operation.

    The warning already contains its private incident reference; safe_http_error
    propagates that same reference and never returns the raw engine output.
    """
    if _engine_failed(result):
        raise safe_http_error(409, "protocol",
            f"The engine could not {operation} the client. The panel operation was not completed.",
            result, req)


def _engine_action(c: Client, db: Session, action, *args):
    """Run a real engine action, dispatched by protocol (owner-validated logic).
    Honest reporting, never fake success. action ∈ engines.{suspend,resume,delete}_ssh_user
    plus 'xray_suspend'/'xray_resume'/'xray_delete' handled here."""
    cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
    if not cfg:
        return _engine_warning("client configuration not found")
    proto = cfg.protocol
    # SSH and UDP-Custom share the real system-account engine
    if engines.is_ssh_engine(cfg) or proto == "UDP-Custom":
        user = _ssh_engine_user(c, cfg) or (c.username if proto == "UDP-Custom" else None)
        if not user:
            return _engine_warning("engine account not found")
        ok_eng, detail = action(user, *args)
        return detail if ok_eng else _engine_warning(detail)
    # ZiVPN: password IS the auth key — real engine edit + service restart
    if proto == "ZiVPN":
        pw = _client_secret(c)
        if not pw:
            return _engine_warning("stored ZiVPN secret unavailable")
        if action is engines.delete_ssh_user:
            ok_eng, detail = engines.delete_zivpn_user(c.username, pw)
        elif action is engines.suspend_ssh_user:
            ok_eng, detail = engines.suspend_zivpn_user(c.username, pw)
        else:
            ok_eng, detail = engines.resume_zivpn_user(c.username, pw)
        return detail if ok_eng else _engine_warning(detail)
    # VLESS / VMess / Trojan: real removal / re-addition in the Xray config
    if proto in ("VLESS", "VMess", "Trojan"):
        if action is engines.suspend_ssh_user or action is engines.delete_ssh_user:
            ok_eng, detail = xray_accounts.remove_client(c.username)
            return detail if ok_eng else _engine_warning(detail)
        # resume → re-add with the stored secret and transport
        secret = _client_secret(c) or c.cred_uuid
        if not secret:
            return _engine_warning("no stored secret — cannot re-add to engine")
        if (getattr(c, "connection_type", None) == "reality"):
            ok_eng, detail = xray_accounts.add_reality_client(c.username, secret)
        else:
            tr = cfg.transport if cfg.transport in ("ws", "grpc", "xhttp") else "ws"
            ok_eng, detail = xray_accounts.add_client(proto, tr, c.username, secret)
        return detail if ok_eng else _engine_warning(detail)
    return _engine_warning(f"no engine action implemented for {proto}")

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
    old_status = c.status
    c.status = "suspended"; db.commit()
    eng = _engine_action(c, db, engines.suspend_ssh_user)
    if _engine_failed(eng):
        c.status = old_status; db.commit()
        _raise_engine_warning(eng, req, "suspend")
    audit(db, actor.id, "client.suspend", "client", c.id, "{}", req.client.host if req.client else "")
    out = {"ok": True, "status": "suspended"}
    if eng is not None:
        out["engine"] = eng
    return out

@router.post("/{client_id}/resume")
def resume_client(client_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    old_status = c.status
    c.status = "active"; db.commit()
    eng = _engine_action(c, db, engines.resume_ssh_user)
    if _engine_failed(eng):
        c.status = old_status; db.commit()
        _raise_engine_warning(eng, req, "reactivate")
    audit(db, actor.id, "client.resume", "client", c.id, "{}", req.client.host if req.client else "")
    out = {"ok": True, "status": "active"}
    if eng is not None:
        out["engine"] = eng
    return out

def _refund_on_delete(db: Session, actor: User, c: Client) -> int:
    """§7 (owner requirement): on deletion before expiry, refund ONLY the
    non-consumed part; if the client is expired, refund NOTHING. The consumed
    part is real measured traffic — never simulated, never guessed."""
    if actor.role == "super_admin":
        return 0
    if _effective_status(c) == "expired":
        return 0
    quota = c.quota_bytes or 0
    consumed = min(c.used_bytes or 0, quota)
    refund = max(0, quota - consumed)
    if refund:
        release(db, actor, refund)
    return refund


@router.delete("/{client_id}")
def delete_client(client_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = _get_client_scoped(db, actor, client_id)
    eng = _engine_action(c, db, engines.delete_ssh_user)
    _raise_engine_warning(eng, req, "delete")
    refunded = _refund_on_delete(db, actor, c)
    db.delete(c); db.commit()
    audit(db, actor.id, "client.delete", "client", client_id, f'{{"refunded_bytes":{refunded}}}',
          req.client.host if req.client else "")
    out = {"ok": True, "refunded_bytes": refunded}
    if eng is not None:
        out["engine"] = eng
    return out


class BulkIn(BaseModel):
    action: str = Field(max_length=16)   # suspend|resume|delete
    ids: list[str]


@router.post("/bulk")
def bulk_action(body: BulkIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """§9 — grouped actions with per-item REAL results (never a fake all-ok)."""
    if body.action not in ("suspend", "resume", "delete"):
        raise HTTPException(400, "Action must be suspend, resume or delete")
    if not body.ids or len(body.ids) > 200:
        raise HTTPException(400, "Provide 1-200 client ids")
    results = []
    for cid in body.ids:
        try:
            if body.action == "suspend":
                r = suspend_client(cid, req, actor, db)
            elif body.action == "resume":
                r = resume_client(cid, req, actor, db)
            else:
                r = delete_client(cid, req, actor, db)
            results.append({"id": cid, "ok": True, **{k: v for k, v in r.items() if k in ("engine", "refunded_bytes")}})
        except HTTPException as e:
            item = {"id": cid, "ok": False, "error": e.detail}
            headers = {k.lower(): v for k, v in (e.headers or {}).items()}
            code = headers.get("x-error-code")
            inc = headers.get("x-incident-id")
            if is_technical_detail(e.detail):
                # Bulk actions return HTTP 200 with per-item results, so the
                # global exception handler cannot sanitize these nested errors.
                category = code or "unexpected"
                safe = safe_http_error(e.status_code, category,
                    "The operation could not be completed for this item.",
                    e.detail, req)
                item["error"] = safe.detail
                item["error_code"] = category
                item["incident_id"] = (safe.headers.get("X-Incident-Id")
                                       or safe.headers.get("x-incident-id"))
            elif code or inc:
                if code:
                    item["error_code"] = code
                if inc:
                    item["incident_id"] = inc
            results.append(item)
    done = sum(1 for r in results if r["ok"])
    audit(db, actor.id, f"client.bulk.{body.action}", "client", "", f'{{"requested":{len(body.ids)},"done":{done}}}',
          req.client.host if req.client else "")
    return {"ok": done == len(results), "done": done, "total": len(results), "results": results}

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
    old_expiry, old_status = c.expires_at, c.status
    c.expires_at = (base or now) + timedelta(days=days)
    c.status = "active"
    db.commit()
    eng = _engine_action(c, db, engines.set_ssh_expiry, c.expires_at)
    if _engine_failed(eng):
        c.expires_at, c.status = old_expiry, old_status
        db.commit()
        _raise_engine_warning(eng, req, "renew")
    audit(db, actor.id, "client.renew", "client", c.id, f'{{"days":{days}}}', req.client.host if req.client else "")
    out = {"ok": True, "expires_at": c.expires_at.isoformat()}
    if eng is not None:
        out["engine"] = eng
    return out


def _node_id_of(db: Session, actor: User, body: CreateClientIn) -> str | None:
    node, _ = resolve_node(db, actor, body.node_id)
    return node.id if node else None


def _validated_common(body: CreateClientIn, actor: User, db: Session, username: str, protocol: str):
    """Shared checks for the validated flows: duration, quota, panel duplicate."""
    try:
        check_days(body.days)
        quota_gb = check_gb(body.quota_gb) or 0
    except ValidationError as e:
        raise HTTPException(400, str(e))
    if db.query(Client).filter(Client.username == username).first():
        raise HTTPException(400, f"Username '{username}' already exists in the panel — choose another one")
    ok, err = check_create_duration(actor.role, body.days)
    if not ok:
        raise HTTPException(400, err)
    return quota_gb


def _allocate_or_400(db: Session, actor: User, quota_bytes: int):
    if actor.role != "super_admin":
        ok2, err2 = allocate(db, actor, quota_bytes)
        if not ok2:
            raise HTTPException(400, err2)


def _store_client(db: Session, actor: User, cfg: VpnConfig, username: str, password: str | None,
                  quota_bytes: int, days: int, connection_type: str | None = None, node_id: str | None = None):
    c = Client(username=username, config_id=cfg.id, created_by=actor.id,
               cred_password_enc=security.encrypt(password) if password else None,
               cred_username_enc=None, connection_type=connection_type, node_id=node_id,
               quota_bytes=quota_bytes,
               expires_at=datetime.now(timezone.utc) + timedelta(days=days))
    try:
        db.add(c)
        db.commit()
        return c
    except Exception:
        db.rollback()
        return None


def _create_udp_custom_client(body: CreateClientIn, cfg: VpnConfig, req: Request, actor: User, db: Session):
    """UDP-Custom — validated: same identifiers as SSH (real system account),
    UDP range 1-65535 (5667 excluded when ZiVPN installed), traffic honestly
    documented as not measurable per user in this engine version."""
    fields, err = validate_client_fields("UDP-Custom", {
        "username": body.username, "password": body.password,
        "transport": body.transport, "path": body.path})
    if err:
        raise HTTPException(400, err)
    username, password = fields["username"], fields["password"]
    quota_gb = _validated_common(body, actor, db, username, "UDP-Custom")
    if engines.ssh_system_user_exists(username):
        raise HTTPException(400, f"Username '{username}' already exists on this VPS (system user) — choose another one")
    quota_bytes = quota_gb * 1024**3
    _allocate_or_400(db, actor, quota_bytes)
    ok_eng, detail = engines.provision_ssh_user(username, password, body.days)
    if not ok_eng:
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise _engine_create_error("UDP-Custom", detail, req)
    svc_ok, svc_detail = engines.udp_custom_service_status()
    c = _store_client(db, actor, cfg, username, password, quota_bytes, body.days, node_id=_node_id_of(db, actor, body))
    if not c:
        engines.delete_ssh_user(username)
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise HTTPException(500, "Database error — client NOT created, system user rolled back, quota released")
    audit(db, actor.id, "client.create", "client", c.id,
          f'{{"username":"{username}","protocol":"UDP-Custom","quota_gb":{quota_gb}}}',
          req.client.host if req.client else "")
    domain = get_settings().panel_domain or "panel.local"
    conn = f"{domain}:1-65535@{username}:{password}"
    return {"id": c.id, "username": c.username,
            "uri": f"udp-custom://{domain}:1-65535?user={username}&pass={password}#CT",
            "expires_at": c.expires_at.isoformat(), "quota_bytes": c.quota_bytes, "used_bytes": 0,
            "account": {"protocol": "UDP-Custom", "username": username, "password": password,
                        "connection": conn, "port_range": "1-65535 (UDP 5667 excluded when ZiVPN is installed)",
                        "expires": c.expires_at.isoformat(), "quota_gb": quota_gb},
            "engine": detail, "service": svc_detail,
            "traffic_accounting": "engine limitation: no reliable per-user measurement in this udp-custom version — global kernel counters only, nothing simulated (documented)"}


def _create_zivpn_client(body: CreateClientIn, cfg: VpnConfig, req: Request, actor: User, db: Session):
    """ZiVPN — validated: username + GLOBALLY unique password (it IS the engine
    auth key), port UDP 5667, real provisioning in /etc/zivpn + service restart."""
    fields, err = validate_client_fields("ZiVPN", {
        "username": body.username, "password": body.password,
        "transport": body.transport, "path": body.path})
    if err:
        raise HTTPException(400, err)
    username, password = fields["username"], fields["password"]
    quota_gb = _validated_common(body, actor, db, username, "ZiVPN")
    # centralized global password uniqueness: panel first, then the real engine config
    for other in db.query(Client).filter(Client.id != "").all():
        ocfg = db.query(VpnConfig).filter(VpnConfig.id == other.config_id).first()
        if ocfg and ocfg.protocol == "ZiVPN" and other.cred_password_enc:
            try:
                if security.decrypt(other.cred_password_enc) == password:
                    raise HTTPException(400, "This password is already used by another ZiVPN client — it must be unique (auth key)")
            except ValueError:
                continue
    if engines.zivpn_password_in_use(password):
        raise HTTPException(400, "This password is already used in the ZiVPN engine — it must be unique (auth key)")
    quota_bytes = quota_gb * 1024**3
    _allocate_or_400(db, actor, quota_bytes)
    ok_eng, detail = engines.provision_zivpn_user(username, password, body.days)
    if not ok_eng:
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise _engine_create_error("ZiVPN", detail, req)
    c = _store_client(db, actor, cfg, username, password, quota_bytes, body.days, node_id=_node_id_of(db, actor, body))
    if not c:
        engines.delete_zivpn_user(username, password)
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise HTTPException(500, "Database error — client NOT created, engine rolled back, quota released")
    audit(db, actor.id, "client.create", "client", c.id,
          f'{{"username":"{username}","protocol":"ZiVPN","quota_gb":{quota_gb}}}',
          req.client.host if req.client else "")
    domain = get_settings().panel_domain or "panel.local"
    return {"id": c.id, "username": c.username,
            "uri": f"zivpn://{domain}:5667?user={username}&pass={password}#CT",
            "expires_at": c.expires_at.isoformat(), "quota_bytes": c.quota_bytes, "used_bytes": 0,
            "account": {"protocol": "ZiVPN", "host": domain, "port_udp": 5667,
                        "username": username, "password": password,
                        "expires": c.expires_at.isoformat(), "quota_gb": quota_gb},
            "engine": detail,
            "traffic_accounting": "engine limitation: no reliable per-user measurement in this zivpn version — global kernel counters only, nothing simulated (documented)"}


def _create_xray_client(body: CreateClientIn, cfg: VpnConfig, req: Request, actor: User, db: Session):
    """VLESS / VMess / Trojan — validated: only REALLY wired transports, UUID
    generated (VLESS/VMess) or password (Trojan), real account added to the
    engine config with backup + validation + controlled restart, importable
    links like the original script, Reality offered only when really configured."""
    reality_ok, reality_info = xray_accounts.reality_available()
    # §1 — ONE PATH per configuration: always the CONFIGURATION's PATH for
    # transports that actually use one. gRPC/Reality have no PATH and must not
    # receive the configuration's ws/xhttp value. The request guard above
    # rejects any different value, so there is no client override.
    requested_transport = body.transport or cfg.transport or "ws"
    effective_path = cfg.path if requested_transport in ("ws", "xhttp", "httpupgrade") else None
    fields, err = validate_client_fields(cfg.protocol, {
        "username": body.username, "password": body.password,
        "transport": requested_transport, "path": effective_path,
        "security": body.security, "sni": body.sni,
        "_reality_available": reality_ok,
    })
    if err:
        raise HTTPException(400, err)
    username, transport = fields["username"], fields["transport"]
    quota_gb = _validated_common(body, actor, db, username, cfg.protocol)
    if cfg.protocol == "Trojan":
        secret = fields.get("password") or _uuid.uuid4().hex  # chosen or generated, per validated logic
    else:
        secret = str(_uuid.uuid4())  # UUID auto-generated — never typed
    quota_bytes = quota_gb * 1024**3
    _allocate_or_400(db, actor, quota_bytes)
    # §1+§4 — provision the REAL external endpoint for this exact PATH before
    # adding the account: a custom configuration PATH now gets its own Xray
    # inbound + nginx location, so the generated link actually works externally
    # (previously nginx only proxied the fixed default paths).
    endpoint_note = ""
    port = None
    if transport == "xhttp" and not fields.get("path"):
        fields["path"] = "/xhttp"  # wired default XHTTP endpoint
    if transport in ("ws", "xhttp") and fields.get("path"):
        from ..services import endpoints
        ok_ep, ep_detail, port, _deferred = endpoints.ensure_endpoint(
            cfg.protocol, transport, fields["path"],
            domain=get_settings().panel_domain or None)
        if not ok_ep:
            if actor.role != "super_admin" and quota_bytes:
                release(db, actor, quota_bytes)
            raise safe_http_error(400, "configuration",
                "The external endpoint could not be provisioned. The client was not created and the quota was released.",
                ep_detail, req)
        endpoint_note = ep_detail
    if transport == "reality":
        ok_eng, detail = xray_accounts.add_reality_client(username, secret)
    else:
        ok_eng, detail = xray_accounts.add_client(
            cfg.protocol, transport, username, secret,
            path=fields.get("path") if transport == "ws" else None,
            port=port)
    if not ok_eng:
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise _engine_create_error(cfg.protocol, detail, req)
    ctype = transport if transport == "reality" else None
    c = _store_client(db, actor, cfg, username, secret, quota_bytes, body.days, connection_type=ctype, node_id=_node_id_of(db, actor, body))
    if c and cfg.protocol in ("VLESS", "VMess"):
        c.cred_uuid = secret          # UUID stored as uuid (Trojan keeps a password)
        c.cred_password_enc = None
        db.commit()
    if not c:
        xray_accounts.remove_client(username)
        if actor.role != "super_admin" and quota_bytes:
            release(db, actor, quota_bytes)
        raise HTTPException(500, "Database error — client NOT created, engine rolled back, quota released")
    audit(db, actor.id, "client.create", "client", c.id,
          f'{{"username":"{username}","protocol":"{cfg.protocol}","transport":"{transport}","quota_gb":{quota_gb}}}',
          req.client.host if req.client else "")
    domain = get_settings().panel_domain or "panel.local"
    account = _xray_card(cfg.protocol, transport, domain, username, secret, fields,
                         c.expires_at.isoformat(), quota_gb, reality_info)
    return {"id": c.id, "username": c.username, "uri": account["links"][0],
            "expires_at": c.expires_at.isoformat(), "quota_bytes": c.quota_bytes, "used_bytes": 0,
            "account": account, "engine": detail, "endpoint": endpoint_note or None,
            "traffic_accounting": "real per-user measurement available via the Xray API (inbound 10085, email = username)"}


def _xray_card(protocol, transport, domain, username, secret, fields, expires, quota_gb, reality_info):
    """Importable links exactly like the original script (ws TLS 443 / NTLS 80 /
    gRPC 443 / xhttp 443 / reality 443) — nothing invented."""
    links = []
    path = fields.get("path")
    sni = fields.get("sni") or domain
    if transport == "reality" and reality_info:
        pbk = reality_info.get("public_key") or ""
        sid = reality_info.get("short_id") or ""
        links.append(f"vless://{secret}@{domain}:{reality_info['port']}?type=tcp&security=reality"
                     f"&sni={reality_info.get('sni') or domain}&fp={reality_info.get('fingerprint','chrome')}"
                     f"&pbk={pbk}&sid={sid}&flow=xtls-rprx-vision#{username}")
    elif transport == "ws":
        p = path or {"VLESS": "/vless", "VMess": "/vmess", "Trojan": "/trws"}[protocol]
        if fields.get("security") == "tls":
            links.append(_xray_link(protocol, domain, 443, secret, "ws", p, "tls", sni, username))
        else:
            links.append(_xray_link(protocol, domain, 80, secret, "ws", p, "none", sni, username))
    elif transport == "grpc":
        svc = f"{protocol.lower()}-grpc"
        links.append(_xray_link(protocol, domain, 443, secret, "grpc", svc, "tls", sni, username))
    elif transport == "xhttp":
        links.append(_xray_link(protocol, domain, 443, secret, "xhttp", path or "/xhttp", "tls", sni, username))
    return {"protocol": protocol, "username": username,
            ("uuid" if protocol != "Trojan" else "password"): secret,
            "transport": transport, "sni": sni, "path": path,
            "links": links, "expires": expires, "quota_gb": quota_gb}


def _xray_link(protocol, domain, port, secret, net, path, security, sni, tag):
    import base64, json as _j
    if protocol == "VLESS":
        return f"vless://{secret}@{domain}:{port}?type={net}&security={security}&sni={sni}&path={path}#{tag}"
    if protocol == "VMess":
        obj = {"v": "2", "ps": tag, "add": domain, "port": str(port), "id": secret, "aid": "0",
               "net": net, "path": path, "tls": security, "sni": sni}
        return "vmess://" + base64.b64encode(_j.dumps(obj).encode()).decode()
    return f"trojan://{secret}@{domain}:{port}?type={net}&security={security}&sni={sni}&path={path}#{tag}"
