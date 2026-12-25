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
