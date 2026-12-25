"""Hierarchy + branch isolation. Super admin sees all, others only descendants."""
from sqlalchemy.orm import Session
from ..models import User

def descendants(db: Session, user_id: str) -> set[str]:
    """All descendant IDs (recursive, cycle-safe)."""
    result = set()
    stack = [user_id]
    while stack:
        cur = stack.pop()
        children = db.query(User).filter(User.parent_id == cur).all()
        for ch in children:
            if ch.id not in result:
                result.add(ch.id)
                stack.append(ch.id)
    return result

def visible_user_ids(db: Session, actor: User) -> set[str] | None:
    """None = global (super_admin). Else self + descendants."""
    if actor.role == "super_admin":
        return None
    return {actor.id} | descendants(db, actor.id)

def can_manage(db: Session, actor: User, target_id: str) -> bool:
    if actor.role == "super_admin":
        return True
    return target_id in visible_user_ids(db, actor)

def can_create_role(actor: User, new_role: str) -> bool:
    if actor.role == "super_admin":
        return True
    if actor.role == "admin":
        return new_role == "reseller"  # admin can only create resellers, never admins
    if actor.role == "reseller":
        return new_role == "sub_reseller" and actor.can_create_sub
    return False  # sub_reseller/client cannot create
