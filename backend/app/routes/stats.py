from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Client, User
from .users import current_user

router = APIRouter()

@router.get("/traffic")
def traffic(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    q = db.query(Client)
    if actor.role != "super_admin":
        q = q.filter(Client.created_by == actor.id)
    return [{"username": c.username, "used_gb": round((c.used_bytes or 0)/1024**3, 2), "quota_gb": round((c.quota_bytes or 0)/1024**3, 2)} for c in q.all()]
