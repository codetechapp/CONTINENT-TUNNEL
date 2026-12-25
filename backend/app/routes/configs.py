from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from ..database import get_db
from ..models import VpnConfig, Assignment, User
from ..services.protocols import validate_config
from .users import current_user

router = APIRouter()

class CreateConfigIn(BaseModel):
    name: str
    protocol: str
    engine: str
    transport: str
    path: str | None = None
    ports: str = ""
    kind: str = "local"

@router.post("/")
def create_config(body: CreateConfigIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin": raise HTTPException(403, "Super admin only")
    ok, err = validate_config(body.protocol, body.transport)
    if not ok: raise HTTPException(400, err)
    # PATH only when transport needs it (ws/grpc/xhttp)
    path = body.path if body.transport in ("ws", "httpupgrade", "grpc", "xhttp") else None
    cfg = VpnConfig(name=body.name, protocol=body.protocol, engine=body.engine, transport=body.transport, path=path, ports=body.ports, kind=body.kind)
    db.add(cfg); db.commit()
    return {"id": cfg.id, "name": cfg.name}

@router.get("/")
def list_configs(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    cfgs = db.query(VpnConfig).all()
    if actor.role == "super_admin":
        return [{"id": c.id, "name": c.name, "protocol": c.protocol, "transport": c.transport, "path": c.path, "ports": c.ports} for c in cfgs]
    # Confidentiality: only name (backend never sends protocol/path/secrets)
    assigned = {a.config_id for a in db.query(Assignment).filter(Assignment.user_id == actor.id).all()}
    return [{"id": c.id, "name": c.name} for c in cfgs if c.id in assigned]
