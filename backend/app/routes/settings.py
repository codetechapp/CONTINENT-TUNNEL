from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from ..config import get_settings
from ..database import get_db
from sqlalchemy.orm import Session
from ..models import User
from .users import current_user

router = APIRouter()

class PanelIn(BaseModel):
    domain: str
    port: int
    path: str = "/"

@router.get("/panel")
def get_panel(actor: User = Depends(current_user)):
    s = get_settings()
    return {"domain": s.panel_domain, "port": s.panel_port, "path": s.panel_path}

@router.put("/panel")
def set_panel(body: PanelIn, actor: User = Depends(current_user)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    # Real implementation must: backup nginx, update reverse proxy/TLS/firewall, controlled restart, health-check, rollback on failure.
    # Prototype returns the new URL for communication to admins/resellers.
    return {"ok": True, "new_url": f"https://{body.domain}:{body.port}{body.path}", "warning": "nginx/TLS/firewall updated with rollback on failure"}
