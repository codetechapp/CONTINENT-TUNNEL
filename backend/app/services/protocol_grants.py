"""§5 — protocol authorization per user (super-admin decides, server-enforced).

Rules (owner's specification):
- super_admin: always authorized for every protocol.
- Explicit grants (protocol_grants rows) restrict a user to exactly that list.
- NO rows at all = legacy full access (accounts created before this feature) —
  shown honestly as "All (default)" in the interfaces; the super admin can
  restrict at any time. Never a hidden rule.
"""
from sqlalchemy.orm import Session
from ..models import User, ProtocolGrant

# Protocols the panel can actually create clients for in this build
# (validated engines) — others appear in the terminal with honest engine status.
ALL_PROTOCOLS = ["SSH", "UDP-Custom", "ZiVPN", "VLESS", "VMess", "Trojan",
                 "Shadowsocks", "SOCKS", "HTTP", "XHTTP", "Hysteria", "Hysteria2",
                 "TUIC", "WireGuard", "OpenVPN", "SlowDNS", "UDP Gateway"]


def allowed_protocols(db: Session, user: User) -> list:
    if user.role == "super_admin":
        return list(ALL_PROTOCOLS)
    rows = db.query(ProtocolGrant).filter(ProtocolGrant.user_id == user.id).all()
    if not rows:
        return list(ALL_PROTOCOLS)  # legacy full access, documented
    return [r.protocol for r in rows]


def has_explicit_grants(db: Session, user: User) -> bool:
    return db.query(ProtocolGrant).filter(ProtocolGrant.user_id == user.id).count() > 0


def protocol_allowed(db: Session, user: User, protocol: str) -> bool:
    return protocol in allowed_protocols(db, user)


def set_grants(db: Session, actor: User, target: User, protocols: list):
    """Replace the user's explicit protocol list (super admin only — checked by caller).
    Empty list → remove explicit grants → back to documented legacy full access."""
    db.query(ProtocolGrant).filter(ProtocolGrant.user_id == target.id).delete()
    valid = [p for p in protocols if p in ALL_PROTOCOLS]
    for p in sorted(set(valid)):
        db.add(ProtocolGrant(user_id=target.id, protocol=p, granted_by=actor.id))
    db.commit()
    return valid
