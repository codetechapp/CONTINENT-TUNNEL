"""Audit logging for sensitive operations (no secrets in details)."""
from sqlalchemy.orm import Session
from ..models import AuditLog

def audit(db: Session, actor_id: str | None, action: str, target_type: str = "", target_id: str = "", details: str = "{}", ip: str = ""):
    db.add(AuditLog(actor_id=actor_id, action=action, target_type=target_type,
                    target_id=target_id, details=details[:2000], ip=ip[:64]))
    db.commit()
