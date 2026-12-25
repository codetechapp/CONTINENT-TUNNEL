from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import User
from ..services.quotas import remaining_bytes
from .users import current_user

router = APIRouter()


@router.get("/me")
def my_quota(actor: User = Depends(current_user)):
    """Single source of truth for the caller's quota.

    REAL BUG FIX (2026-12-26): the panel reads `allocated_bytes` /
    `used_bytes` / `remaining_bytes`, but this route used to return only
    `allocated` / `used` / `remaining`. Every limited reseller therefore saw
    "Illimité" (undefined != null was false). Both schemas are returned now —
    the `_bytes` ones are canonical, the short ones kept for API compatibility.
    None = genuinely unlimited (super admin only); 0 = limited to zero.
    """
    allocated = actor.quota_bytes
    used = actor.used_bytes or 0
    remaining = remaining_bytes(actor)
    return {
        "allocated_bytes": allocated,
        "used_bytes": used,
        "remaining_bytes": remaining,
        "allocated": allocated,   # legacy alias
        "used": used,             # legacy alias
        "remaining": remaining,   # legacy alias
        "unlimited": allocated is None,
    }
