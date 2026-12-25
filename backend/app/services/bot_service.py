"""§11 — Telegram bot service logic (server side, centralized).

The bot NEVER has its own database or rules: it calls /api/bot/action with the
service secret + the telegram id of the human; the backend maps that telegram
id to a panel account and executes the action WITH THAT USER'S permissions —
same quotas, same anti-duplicates, same validations (§11 requirements).
"""
import hashlib
import json
import secrets

from sqlalchemy.orm import Session
from ..models import BotSettings, User

ACTIONS = ["summary", "permissions", "clients", "client_detail", "users", "stats", "protocols",
           "create_client", "create_account", "suspend_client", "resume_client", "delete_client",
           "renew_client", "quota_client",
           # §2.1 access requests (request_access/access_status are allowed
           # BEFORE a tg_id is mapped to a panel account)
           "request_access", "access_status", "access_requests", "access_accounts", "access_decide",
           # First-start registration is pre-auth (service secret required);
           # the super-admin user list requires an authenticated panel actor.
           "register_start", "bot_users"]
PRE_AUTH_ACTIONS = {"request_access", "access_status", "register_start"}


def super_admin_tg_ids(db: Session) -> list[int]:
    """Telegram ids mapped to super-admin accounts — where access requests and
    sensitive alerts are sent (real ids from BotSettings, never invented)."""
    out = []
    for a in bot_admins(get_bot_settings(db)):
        u = db.query(User).filter(User.id == a.get("user_id")).first()
        if u and u.role == "super_admin" and u.status == "active":
            try:
                out.append(int(a["tg_id"]))
            except (TypeError, ValueError, KeyError):
                continue
    return out


def grant_bot_access(db: Session, tg_id: int, user: User) -> bool:
    """Map a Telegram id to a panel account (used when a request is accepted).
    The new user acts with THAT account's real permissions/quotas."""
    if user.role == "client" or user.status != "active":
        return False
    s = get_bot_settings(db)
    admins = bot_admins(s)
    if any(int(a.get("tg_id", -1)) == int(tg_id) for a in admins):
        return True  # already mapped
    admins.append({"tg_id": int(tg_id), "user_id": user.id, "username": user.username})
    set_bot_admins(db, admins)
    return True


def get_bot_settings(db: Session) -> BotSettings:
    s = db.query(BotSettings).filter(BotSettings.id == "main").first()
    if not s:
        s = BotSettings(id="main")
        db.add(s)
        db.commit()
    return s


def init_secret(db: Session) -> str:
    """Generate/rotate the service secret. Returned ONCE, stored as sha256."""
    s = get_bot_settings(db)
    secret = secrets.token_urlsafe(32)
    s.secret_hash = hashlib.sha256(secret.encode()).hexdigest()
    db.commit()
    return secret


def verify_secret(db: Session, secret: str) -> bool:
    s = get_bot_settings(db)
    if not s.secret_hash or not secret:
        return False
    return secrets.compare_digest(s.secret_hash, hashlib.sha256(secret.encode()).hexdigest())


def bot_admins(s: BotSettings) -> list:
    try:
        v = json.loads(s.admins or "[]")
        return v if isinstance(v, list) else []
    except ValueError:
        return []


def set_bot_admins(db: Session, admins: list) -> list:
    """admins = [{"tg_id": int, "user_id": str}] — each telegram admin acts as
    the mapped panel account (permissions/quotas enforced server-side)."""
    s = get_bot_settings(db)
    clean = []
    for a in admins:
        try:
            tg = int(a.get("tg_id"))
        except (TypeError, ValueError):
            continue
        u = db.query(User).filter(User.id == str(a.get("user_id", ""))).first()
        if not u or u.role == "client" or u.status != "active":
            continue
        if not any(c["tg_id"] == tg for c in clean):
            clean.append({"tg_id": tg, "user_id": u.id, "username": u.username})
    s.admins = json.dumps(clean)
    db.commit()
    return clean


def actor_for_tg(db: Session, tg_id) -> User | None:
    s = get_bot_settings(db)
    for a in bot_admins(s):
        try:
            if int(a.get("tg_id")) == int(tg_id):
                u = db.query(User).filter(User.id == a.get("user_id")).first()
                if u and u.status == "active":
                    return u
        except (TypeError, ValueError):
            continue
    return None
