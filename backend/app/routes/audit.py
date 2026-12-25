"""Audit log viewing — super admin only. No secrets ever stored."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import AuditLog, User
from .users import current_user

router = APIRouter()

@router.get("/")
def list_audit(page: int = 1, per: int = 50, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    per = min(max(1, per), 200)
    q = db.query(AuditLog).order_by(AuditLog.created_at.desc())
    total = q.count()
    items = q.offset((max(1, page) - 1) * per).limit(per).all()
    return {"total": total, "page": page, "items": [
        {"id": a.id, "actor_id": a.actor_id, "action": a.action, "target_type": a.target_type,
         "target_id": a.target_id, "details": a.details, "ip": a.ip,
         "created_at": a.created_at.isoformat() if a.created_at else None} for a in items]}
