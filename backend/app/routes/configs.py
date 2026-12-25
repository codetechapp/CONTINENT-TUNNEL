"""Configurations — super-admin imposes protocol/transport/path; beneficiaries see name only.
Config access per user is explicit (assignments), never automatic."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from ..database import get_db
from ..models import VpnConfig, Assignment, User
from ..services.protocols import validate_config, MATRIX
from ..services.audit import audit
from ..validation import check_name, check_path, check_ports, ValidationError
from .users import current_user

router = APIRouter()

class CreateConfigIn(BaseModel):
    name: str = Field(max_length=128)
    protocol: str = Field(max_length=32)
    engine: str = Field(max_length=32, default="")
    transport: str = Field(max_length=32, default="raw")
    path: str | None = None
    ports: str = Field(max_length=256, default="")
    kind: str = "local"

class AssignIn(BaseModel):
    user_id: str = Field(max_length=36)

@router.post("/")
def create_config(body: CreateConfigIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    try:
        name = check_name(body.name, "Config name")
        path = check_path(body.path)
        ports = check_ports(body.ports)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    ok, err = validate_config(body.protocol, body.transport)
    if not ok:
        raise HTTPException(400, err)
    spec = MATRIX.get(body.protocol, {})
    engine = body.engine or spec.get("engine", "").split("/")[0]
    # PATH only when transport requires it
    if body.transport not in ("ws", "httpupgrade", "grpc", "xhttp"):
        path = None
    elif not path:
        raise HTTPException(400, f"PATH required for transport {body.transport}")
    if db.query(VpnConfig).filter(VpnConfig.name == name).first():
        raise HTTPException(400, "Config name already exists")
    cfg = VpnConfig(name=name, protocol=body.protocol, engine=engine,
                    transport=body.transport, path=path, ports=ports, kind=body.kind)
    db.add(cfg); db.commit()
    audit(db, actor.id, "config.create", "config", cfg.id, f'{{"protocol":"{body.protocol}"}}', req.client.host if req.client else "")
    return {"id": cfg.id, "name": cfg.name}

@router.get("/")
def list_configs(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    cfgs = db.query(VpnConfig).all()
    if actor.role == "super_admin":
        return [{"id": c.id, "name": c.name, "protocol": c.protocol, "engine": c.engine,
                 "transport": c.transport, "path": c.path, "ports": c.ports, "kind": c.kind} for c in cfgs]
    # Confidentiality: beneficiaries only see the name (backend never sends protocol/path/secrets)
    assigned = {a.config_id for a in db.query(Assignment).filter(Assignment.user_id == actor.id).all()}
    return [{"id": c.id, "name": c.name} for c in cfgs if c.id in assigned]

@router.post("/{config_id}/assign")
def assign_config(config_id: str, body: AssignIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    cfg = db.query(VpnConfig).filter(VpnConfig.id == config_id).first()
    if not cfg:
        raise HTTPException(404, "Config not found")
    u = db.query(User).filter(User.id == body.user_id).first()
    if not u:
        raise HTTPException(404, "User not found")
    if not db.query(Assignment).filter(Assignment.config_id == config_id, Assignment.user_id == body.user_id).first():
        db.add(Assignment(config_id=config_id, user_id=body.user_id)); db.commit()
    audit(db, actor.id, "config.assign", "config", config_id, f'{{"user":"{u.username}"}}', req.client.host if req.client else "")
    return {"ok": True}

@router.delete("/{config_id}/assign/{user_id}")
def unassign_config(config_id: str, user_id: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    db.query(Assignment).filter(Assignment.config_id == config_id, Assignment.user_id == user_id).delete()
    db.commit()
    audit(db, actor.id, "config.unassign", "config", config_id, "{}", req.client.host if req.client else "")
    return {"ok": True}
