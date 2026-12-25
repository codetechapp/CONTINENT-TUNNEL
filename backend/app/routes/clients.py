from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
from ..database import get_db
from ..models import Client, VpnConfig, User
from ..services.durations import check_create_duration, check_renewal
from ..services.quotas import allocate
from ..services.protocols import generate_credentials, build_client_uri, validate_config
from .users import current_user

router = APIRouter()

class CreateClientIn(BaseModel):
    username: str
    config_id: str
    days: int = 30
    quota_gb: int = 50

@router.post("/")
def create_client(body: CreateClientIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if "@" not in body.username: raise HTTPException(400, "Username must contain @")
    if db.query(Client).filter(Client.username == body.username).first(): raise HTTPException(400, "Exists")
    cfg = db.query(VpnConfig).filter(VpnConfig.id == body.config_id).first()
    if not cfg: raise HTTPException(404, "Config not found")
    # Reseller sees only name; backend resolves real protocol (confidentiality)
    ok, err = check_create_duration(actor.role, body.days)
    if not ok: raise HTTPException(400, err)
    quota_bytes = int(body.quota_gb * 1024**3)
    if actor.role != "super_admin":
        ok2, err2 = allocate(db, actor, quota_bytes)
        if not ok2: raise HTTPException(400, err2)
    creds = generate_credentials(cfg.protocol)
    c = Client(username=body.username, config_id=cfg.id, created_by=actor.id,
               cred_uuid=creds.get("uuid"), cred_password_enc=creds.get("password"),
               quota_bytes=quota_bytes, expires_at=datetime.now(timezone.utc) + timedelta(days=body.days))
    db.add(c); db.commit()
    uri = build_client_uri(cfg.protocol, "example.com", 443, creds, cfg.transport, cfg.path)
    return {"id": c.id, "username": c.username, "uri": uri, "expires_at": c.expires_at}

@router.get("/")
def list_clients(q: str = "", config: str = "", status: str = "", page: int = 1, per: int = 20,
                 actor: User = Depends(current_user), db: Session = Depends(get_db)):
    query = db.query(Client)
    if actor.role != "super_admin":
        query = query.filter(Client.created_by == actor.id)
    if q: query = query.filter(Client.username.ilike(f"%{q}%"))
    if status: query = query.filter(Client.status == status)
    total = query.count()
    items = query.offset((page-1)*per).limit(per).all()
    out = []
    for c in items:
        cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
        out.append({"id": c.id, "username": c.username, "config": cfg.name if cfg else "", "status": c.status, "expires_at": c.expires_at})
    return {"total": total, "page": page, "items": out}

@router.post("/{client_id}/renew")
def renew(client_id: str, days: int, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.query(Client).filter(Client.id == client_id).first()
    if not c: raise HTTPException(404, "Not found")
    ok, err = check_renewal(actor.role, c.expires_at, days, c.created_by == actor.id)
    if not ok: raise HTTPException(400, err)
    base = c.expires_at if c.expires_at > datetime.now(timezone.utc) else datetime.now(timezone.utc)
    c.expires_at = base + timedelta(days=days); c.status = "active"; db.commit()
    return {"ok": True, "expires_at": c.expires_at}
