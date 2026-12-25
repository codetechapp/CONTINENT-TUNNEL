"""User management — super-admin total control, hierarchy, quota distribution tracking.
All values computed from real DB data. Role change preserves clients/configs/history."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from datetime import datetime, timezone, timedelta
from ..database import get_db
from ..models import User, Client, VpnConfig, Assignment, Node, NodeAssignment
from ..auth import hash_password, decode_token, verify_password
from ..services.hierarchy import visible_user_ids, can_create_role, descendants
from ..services.durations import check_create_duration
from ..services.quotas import allocate, release, remaining_bytes
from ..services.protocol_grants import allowed_protocols, has_explicit_grants, set_grants, ALL_PROTOCOLS
from ..services.audit import audit
from ..validation import check_username, check_password, check_days, check_gb, check_date, ValidationError

router = APIRouter()

def current_user(req: Request, db: Session = Depends(get_db)) -> User:
    tok = req.headers.get("Authorization", "").replace("Bearer ", "")
    if not tok:
        raise HTTPException(401, "Missing token")
    try:
        payload = decode_token(tok)
    except Exception:
        raise HTTPException(401, "Invalid or expired token")
    u = db.query(User).filter(User.id == payload["sub"]).first()
    if not u or u.status != "active":
        raise HTTPException(401, "Inactive user")
    # §15 — real server-side revocation: the session (jti) must still exist.
    # Logout and password changes delete rows → the token dies immediately.
    from ..models import Session as DBSession
    jti = payload.get("jti")
    if jti and not db.query(DBSession).filter(DBSession.jti == jti).first():
        raise HTTPException(401, "Session revoked — sign in again")
    return u

class CreateUserIn(BaseModel):
    username: str = Field(max_length=128)
    password: str = Field(max_length=256)
    role: str
    days: int = 30
    quota_gb: int | None = None
    can_create_sub: bool = False
    protocols: list[str] | None = None   # §5: protocols this user may create (super admin decides)
    # §5.4 — resource attribution at creation: the creator may only attribute
    # resources they themselves hold (super admin: any). Never privilege escalation.
    config_ids: list[str] | None = None
    node_ids: list[str] | None = None

class UpdateUserIn(BaseModel):
    role: str | None = None
    status: str | None = None
    quota_gb: int | None = None
    expiry: str | None = None
    can_create_sub: bool | None = None
    password: str | None = None
    username: str | None = None

def _quota_breakdown(db: Session, u: User) -> dict:
    """Real quota distribution: attributed / distributed to clients / to sub-resellers / remaining / counts."""
    children = db.query(User).filter(User.parent_id == u.id).all()
    child_ids = [c.id for c in children]
    # Sub-reseller quota = sum of their attributed quotas
    distributed_subs = sum(c.quota_bytes or 0 for c in children)
    # Client quota = sum of attributed client quotas (own clients)
    q_clients = db.query(Client).filter(Client.created_by == u.id)
    distributed_clients = sum(c.quota_bytes or 0 for c in q_clients.all())
    n_clients = q_clients.count()
    n_children = len(children)
    attributed = u.quota_bytes  # None = unlimited (super admin)
    if attributed is None:
        remaining = None
    else:
        remaining = max(0, attributed - distributed_clients - distributed_subs)
    return {"attributed_bytes": attributed, "used_bytes": u.used_bytes or 0,
            "distributed_clients_bytes": distributed_clients,
            "distributed_subs_bytes": distributed_subs,
            "remaining_bytes": remaining,
            "client_count": n_clients, "child_count": n_children}

@router.post("/")
def create_user(body: CreateUserIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    try:
        username = check_username(body.username)
        check_password(body.password)
        check_days(body.days)
        quota_gb = check_gb(body.quota_gb)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    if db.query(User).filter(User.username == username).first():
        raise HTTPException(400, "Username already exists")
    if body.role not in ("admin", "reseller", "sub_reseller"):
        raise HTTPException(400, "Invalid role")
    if not can_create_role(actor, body.role):
        raise HTTPException(403, "Not allowed to create this role")
    ok, err = check_create_duration(actor.role, body.days)
    if not ok:
        raise HTTPException(400, err)
    # can_create_sub: ONLY super admin may grant it — never automatic
    can_sub = bool(body.can_create_sub) if actor.role == "super_admin" else False
    # Quota: None = genuinely unlimited, and ONLY the super admin may create an
    # unlimited account. 0 GB = LIMITED TO ZERO (never "unlimited" — that used to
    # silently turn a limited reseller's child into an unlimited one).
    if actor.role == "super_admin":
        quota_bytes = None if quota_gb is None else quota_gb * 1024**3
    else:
        if quota_gb is None:
            db.rollback()
            raise HTTPException(400, "Set an explicit quota (GB) for this account — 0 means limited to zero, never unlimited")
        quota_bytes = quota_gb * 1024**3
    if quota_bytes and actor.role != "super_admin":
        ok2, err2 = allocate(db, actor, quota_bytes)
        if not ok2:
            raise HTTPException(400, err2)
    # §5.4 — validate attributable resources BEFORE creating the account:
    # a reseller may only attribute configurations/nodes they themselves hold.
    from ..services.nodes import visible_nodes
    cfg_ids = list(dict.fromkeys(body.config_ids or []))
    node_ids = list(dict.fromkeys(body.node_ids or []))
    if actor.role == "super_admin":
        allowed_cfg = {c.id for c in db.query(VpnConfig).all()}
        allowed_nodes = {n.id for n in db.query(Node).filter(Node.status == "active").all()}
    else:
        allowed_cfg = {a.config_id for a in db.query(Assignment).filter(Assignment.user_id == actor.id).all()}
        allowed_nodes = {n.id for n in visible_nodes(db, actor)}
    bad_cfg = [c for c in cfg_ids if c not in allowed_cfg]
    bad_node = [n for n in node_ids if n not in allowed_nodes]
    if bad_cfg or bad_node:
        raise HTTPException(403, "You can only attribute resources you yourself have access to "
                                 f"(invalid configs: {bad_cfg or 'none'}; invalid nodes: {bad_node or 'none'})")
    u = User(username=username, password_hash=hash_password(body.password), role=body.role,
             parent_id=actor.id, can_create_sub=can_sub, quota_bytes=quota_bytes,
             expires_at=datetime.now(timezone.utc) + timedelta(days=body.days))
    db.add(u); db.commit()
    for cid in cfg_ids:
        db.add(Assignment(config_id=cid, user_id=u.id))
    for nid in node_ids:
        db.add(NodeAssignment(node_id=nid, user_id=u.id))
    if cfg_ids or node_ids:
        db.commit()
    # §5 — protocol authorization: super admin may restrict explicitly at creation;
    # otherwise documented legacy full access (shown as "All (default)" in the UIs).
    if body.protocols is not None and actor.role == "super_admin":
        bad = [p for p in body.protocols if p not in ALL_PROTOCOLS]
        if bad:
            db.rollback()
            raise HTTPException(400, f"Unknown protocols: {', '.join(bad)}")
        set_grants(db, actor, u, body.protocols)
    audit(db, actor.id, "user.create", "user", u.id, f'{{"role":"{body.role}"}}', req.client.host if req.client else "")
    return {"id": u.id, "username": u.username, "role": u.role, "can_create_sub": u.can_create_sub,
            "protocols": allowed_protocols(db, u)}

@router.get("/")
def list_users(q: str = "", role: str = "", status: str = "", group: str = "",
               page: int = 1, per: int = 50,
               actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """List with real quota breakdown. group=creator → grouped by creator (branch tree)."""
    page = max(1, page); per = min(max(1, per), 100)
    ids = visible_user_ids(db, actor)
    query = db.query(User)
    if ids is not None:
        query = query.filter(User.id.in_(ids))
    if q:
        query = query.filter(User.username.ilike(f"%{q}%"))
    if role:
        query = query.filter(User.role == role)
    if status:
        query = query.filter(User.status == status)
    total = query.count()
    items = query.order_by(User.username).offset((page - 1) * per).limit(per).all()

    def row(u: User) -> dict:
        parent = db.query(User).filter(User.id == u.parent_id).first() if u.parent_id else None
        d = _quota_breakdown(db, u)
        exp = None
        if u.expires_at:
            exp = u.expires_at if u.expires_at.tzinfo else u.expires_at.replace(tzinfo=timezone.utc)
        return {"id": u.id, "username": u.username, "role": u.role, "status": u.status,
                "parent_id": u.parent_id, "parent": parent.username if parent else "—",
                "can_create_sub": u.can_create_sub, "expires_at": u.expires_at.isoformat() if u.expires_at else None,
                "expired": bool(exp and exp < datetime.now(timezone.utc) and u.role != "super_admin"),
                "protocols": allowed_protocols(db, u), "protocols_explicit": has_explicit_grants(db, u),
                **d}

    out = [row(u) for u in items]
    if group == "creator":
        # Group by creator: direct children of super-admin first, then per-creator branches
        groups: dict[str, list] = {}
        for u in items:
            key = u.parent_id or "root"
            groups.setdefault(key, []).append(row(u))
        # Resolve group labels
        labeled = []
        for key, members in groups.items():
            if key == "root":
                label = "Created by super-admin"
            else:
                pu = db.query(User).filter(User.id == key).first()
                label = f"Created by {pu.username}" if pu else key
            labeled.append({"creator_id": key, "label": label, "members": members})
        # Super-admin group first
        labeled.sort(key=lambda g: 0 if g["creator_id"] == "root" else 1)
        return {"total": total, "page": page, "per": per, "groups": labeled, "items": out}
    return {"total": total, "page": page, "per": per, "items": out}

@router.get("/{user_id}")
def get_user(user_id: str, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    ids = visible_user_ids(db, actor)
    if ids is not None and user_id not in ids:
        raise HTTPException(403, "Not in your branch")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Not found")
    return row_of(db, u)

def row_of(db: Session, u: User) -> dict:
    d = _quota_breakdown(db, u)
    return {"id": u.id, "username": u.username, "role": u.role, "status": u.status,
            "can_create_sub": u.can_create_sub, "parent_id": u.parent_id,
            "expires_at": u.expires_at.isoformat() if u.expires_at else None, **d}

@router.patch("/{user_id}")
def update_user(user_id: str, body: UpdateUserIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Super-admin total control: role change (preserves clients/configs/history),
    permissions, quota, duration, status, credentials reset."""
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Not found")
    changes = {}
    try:
        if body.role is not None:
            if body.role not in ("admin", "reseller", "sub_reseller", "client"):
                raise ValidationError("Invalid role")
            # Role change preserves everything: parent_id, clients, configs, used_bytes stay
            if body.role != u.role:
                changes["role"] = f"{u.role}->{body.role}"
                u.role = body.role
        if body.status is not None:
            if body.status not in ("active", "suspended"):
                raise ValidationError("Invalid status")
            changes["status"] = body.status
            u.status = body.status
        if body.quota_gb is not None:
            g = check_gb(body.quota_gb)
            new_bytes = g * 1024**3 if g is not None else None
            if new_bytes is not None:
                # Quota must cover what's already distributed (atomic guard)
                d = _quota_breakdown(db, u)
                already = d["distributed_clients_bytes"] + d["distributed_subs_bytes"]
                if new_bytes < already:
                    raise ValidationError(f"New quota ({g} GB) below already distributed ({already // 1024**3} GB)")
            changes["quota_gb"] = g
            u.quota_bytes = new_bytes
        if body.expiry is not None:
            d = check_date(body.expiry)
            changes["expiry"] = str(d)
            if d is None:
                u.expires_at = None
            else:
                u.expires_at = datetime(d.year, d.month, d.day, tzinfo=timezone.utc)
        if body.can_create_sub is not None:
            # Only super admin reaches this endpoint → allowed to grant
            changes["can_create_sub"] = bool(body.can_create_sub)
            u.can_create_sub = bool(body.can_create_sub)
        if body.password is not None:
            check_password(body.password)
            changes["password"] = "reset"
            u.password_hash = hash_password(body.password)
        if body.username is not None:
            username = check_username(body.username)
            if username != u.username and db.query(User).filter(User.username == username).first():
                raise ValidationError("Username already exists")
            changes["username"] = username
            u.username = username
    except ValidationError as e:
        db.rollback()
        raise HTTPException(400, str(e))
    db.commit()
    audit(db, actor.id, "user.update", "user", u.id, str(changes)[:500], req.client.host if req.client else "")
    return {"ok": True, "changes": changes}

class ResourcesIn(BaseModel):
    config_ids: list[str] = []
    node_ids: list[str] = []


@router.put("/{user_id}/resources")
def set_user_resources(user_id: str, body: ResourcesIn, req: Request,
                       actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """§5.1/§5.4 — assign or REMOVE configurations/nodes from an account
    (super admin: any account; others: only their own branch, and only resources
    they themselves hold — never privilege escalation). Existing clients keep
    working: attribution gates NEW client creation only."""
    from ..services.nodes import visible_nodes
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(404, "User not found")
    if actor.role == "super_admin":
        allowed_cfg = {c.id for c in db.query(VpnConfig).all()}
        allowed_nodes = {n.id for n in db.query(Node).filter(Node.status == "active").all()}
    else:
        if target.id not in descendants(db, actor.id):
            raise HTTPException(403, "Not in your branch")
        allowed_cfg = {a.config_id for a in db.query(Assignment).filter(Assignment.user_id == actor.id).all()}
        allowed_nodes = {n.id for n in visible_nodes(db, actor)}
    cfg_ids = list(dict.fromkeys(body.config_ids or []))
    node_ids = list(dict.fromkeys(body.node_ids or []))
    bad_cfg = [c for c in cfg_ids if c not in allowed_cfg]
    bad_node = [n for n in node_ids if n not in allowed_nodes]
    if bad_cfg or bad_node:
        raise HTTPException(403, "You can only attribute resources you yourself have access to "
                                 f"(invalid configs: {bad_cfg or 'none'}; invalid nodes: {bad_node or 'none'})")
    db.query(Assignment).filter(Assignment.user_id == target.id).delete()
    db.query(NodeAssignment).filter(NodeAssignment.user_id == target.id).delete()
    for cid in cfg_ids:
        db.add(Assignment(config_id=cid, user_id=target.id))
    for nid in node_ids:
        db.add(NodeAssignment(node_id=nid, user_id=target.id))
    db.commit()
    audit(db, actor.id, "user.resources", "user", target.id,
          f'{{"config_ids":{cfg_ids},"node_ids":{node_ids}}}', req.client.host if req.client else "")
    return {"ok": True, "config_ids": cfg_ids, "node_ids": node_ids}


@router.delete("/{user_id}")
def delete_user(user_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Not found")
    if u.role == "super_admin":
        raise HTTPException(400, "Cannot delete a super admin")
    # Refuse if branch still has children (avoid orphaning) unless they are handled first
    n_children = db.query(User).filter(User.parent_id == u.id).count()
    if n_children:
        raise HTTPException(400, f"Delete or move the {n_children} account(s) created by this user first")
    db.delete(u); db.commit()
    audit(db, actor.id, "user.delete", "user", user_id, "{}", req.client.host if req.client else "")
    return {"ok": True}

@router.post("/{user_id}/reset-password")
def reset_password(user_id: str, body: dict, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Super admin resets credentials of any account (new temp password returned once, never stored in clear)."""
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Not found")
    import secrets
    new_pass = body.get("password") or secrets.token_urlsafe(10)
    try:
        check_password(new_pass)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    u.password_hash = hash_password(new_pass); db.commit()
    audit(db, actor.id, "user.reset_password", "user", u.id, '{"via":"super_admin"}', req.client.host if req.client else "")
    return {"ok": True, "temporary_password": new_pass, "note": "Shown once, never logged in clear"}


class ProtocolGrantsIn(BaseModel):
    protocols: list[str]   # [] = back to legacy full access (documented)


@router.get("/{user_id}/protocols")
def get_user_protocols(user_id: str, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """§5 — protocols this user may create clients for."""
    ids = visible_user_ids(db, actor)
    if ids is not None and user_id not in ids:
        raise HTTPException(403, "Not in your branch")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Not found")
    return {"user": u.username, "protocols": allowed_protocols(db, u),
            "explicit": has_explicit_grants(db, u), "all_protocols": ALL_PROTOCOLS}


@router.put("/{user_id}/protocols")
def put_user_protocols(user_id: str, body: ProtocolGrantsIn, req: Request,
                       actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """§5 — super admin sets the exact protocol list of a user. Server-enforced
    at every creation (panel, terminal and bot share this API)."""
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(404, "Not found")
    if u.role == "super_admin":
        raise HTTPException(400, "The super admin is always authorized for every protocol")
    bad = [p for p in body.protocols if p not in ALL_PROTOCOLS]
    if bad:
        raise HTTPException(400, f"Unknown protocols: {', '.join(bad)}")
    applied = set_grants(db, actor, u, body.protocols)
    audit(db, actor.id, "user.protocols", "user", u.id, f'{{"protocols":"{",".join(applied)}"}}',
          req.client.host if req.client else "")
    return {"ok": True, "protocols": allowed_protocols(db, u), "explicit": has_explicit_grants(db, u)}
