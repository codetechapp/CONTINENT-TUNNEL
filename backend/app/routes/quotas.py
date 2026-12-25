from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..services.quotas import remaining_bytes
from .users import current_user

router = APIRouter()

@router.get("/me")
def my_quota(actor: User = Depends(current_user)):
    return {"allocated": actor.quota_bytes, "used": actor.used_bytes, "remaining": remaining_bytes(actor)}
