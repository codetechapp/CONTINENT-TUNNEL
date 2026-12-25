"""Hierarchical quotas with atomic allocation (no over-allocation under concurrency)."""
from sqlalchemy.orm import Session
from sqlalchemy import text
from ..models import User

def remaining_bytes(user: User) -> int | None:
    if user.quota_bytes is None:
        return None  # unlimited
    return user.quota_bytes - (user.used_bytes or 0)

def allocate(db: Session, actor: User, amount_bytes: int) -> tuple[bool, str]:
    """Atomically reserve quota. Returns (ok, error). Uses single UPDATE with guard."""
    if actor.role == "super_admin":
        return True, ""
    if amount_bytes < 0:
        return False, "Amount must be >= 0"
    # Atomic guard: only succeeds if enough remaining
    res = db.execute(
        text("UPDATE users SET used_bytes = used_bytes + :amt WHERE id = :id AND (quota_bytes IS NULL OR used_bytes + :amt <= quota_bytes)"),
        {"amt": amount_bytes, "id": actor.id},
    )
    if res.rowcount == 0:
        db.rollback()
        return False, "Insufficient quota (exhausted blocks new allocations, existing clients kept)"
    db.commit()
    return True, ""

def release(db: Session, actor: User, amount_bytes: int):
    if actor.role == "super_admin":
        return
    u = db.query(User).filter(User.id == actor.id).first()
    if u:
        u.used_bytes = max(0, (u.used_bytes or 0) - amount_bytes)
        db.commit()
