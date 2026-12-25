from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
import uuid
from ..database import get_db
from ..models import User, Session as DBSession, LoginAttempt
from ..auth import hash_password, verify_password, create_token, brute_delay
from ..config import get_settings

router = APIRouter()

class LoginIn(BaseModel):
    username: str
    password: str

@router.post("/login")
def login(body: LoginIn, req: Request, db: Session = Depends(get_db)):
    ip = req.client.host if req.client else "unknown"
    delay = brute_delay(db, ip, body.username)
    if delay:
        import time; time.sleep(delay)
    user = db.query(User).filter(User.username == body.username).first()
    ok = user and verify_password(body.password, user.password_hash) and user.status == "active"
    db.add(LoginAttempt(ip=ip, username=body.username, success=bool(ok)))
    db.commit()
    if not ok:
        raise HTTPException(401, "Invalid credentials")
    # Expiry check: expired reseller cannot log in (data kept)
    if user.expires_at and user.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc) and user.role != "super_admin":
        raise HTTPException(403, "Account expired")
    jti = str(uuid.uuid4())
    exp = datetime.now(timezone.utc) + timedelta(minutes=get_settings().jwt_expire_minutes)
    db.add(DBSession(user_id=user.id, jti=jti, expires_at=exp))
    db.commit()
    return {"access_token": create_token(user.id, jti), "token_type": "bearer", "role": user.role, "username": user.username}


@router.post("/logout")
def logout(req: Request, db: Session = Depends(get_db)):
    """Real server-side logout: the session row is deleted (jti revoked) — the
    token stops working immediately on every interface."""
    import uuid as _u
    from ..auth import decode_token
    from ..models import Session as DBSession
    tok = req.headers.get("Authorization", "").replace("Bearer ", "")
    if not tok:
        return {"ok": True}
    try:
        payload = decode_token(tok)
    except Exception:
        return {"ok": True}
    db.query(DBSession).filter(DBSession.jti == payload.get("jti", "")).delete()
    db.commit()
    return {"ok": True}


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/change-password")
def change_password(body: ChangePasswordIn, req: Request, db: Session = Depends(get_db)):
    """Any logged-in user changes their own password (current one required,
    all other sessions revoked, action audit-logged)."""
    from ..auth import verify_password
    from ..services.audit import audit
    from ..validation import check_password, ValidationError
    from .users import current_user
    actor = current_user(req, db)
    if not verify_password(body.current_password, actor.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    try:
        check_password(body.new_password)
    except ValidationError as e:
        raise HTTPException(400, str(e))
    if body.new_password == body.current_password:
        raise HTTPException(400, "New password must differ from the current one")
    actor.password_hash = hash_password(body.new_password)
    # revoke every existing session except none — fresh login required everywhere
    from ..models import Session as DBSession
    db.query(DBSession).filter(DBSession.user_id == actor.id).delete()
    db.commit()
    audit(db, actor.id, "auth.change_password", "user", actor.id, "{}",
          req.client.host if req.client else "")
    return {"ok": True, "note": "Password changed — all sessions revoked, sign in again."}


@router.get("/me")
def me(req: Request, db: Session = Depends(get_db)):
    """Current account — used by every interface to restore a session (page reload)."""
    from .users import current_user
    from ..services.quotas import remaining_bytes
    actor = current_user(req, db)
    return {"id": actor.id, "username": actor.username, "role": actor.role,
            "can_create_sub": actor.can_create_sub,
            "quota_bytes": actor.quota_bytes, "used_bytes": actor.used_bytes,
            "remaining_bytes": remaining_bytes(actor),
            "expires_at": actor.expires_at.isoformat() if actor.expires_at else None}
