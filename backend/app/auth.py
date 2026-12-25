"""Auth: JWT (1h), bcrypt, anti brute-force progressive (daily reset Africa/Douala)."""
from datetime import datetime, timezone, timedelta
from jose import jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from .config import get_settings
from .models import LoginAttempt

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")

def hash_password(p: str) -> str: return pwd.hash(p)
def verify_password(p: str, h: str) -> bool: return pwd.verify(p, h)

def create_token(user_id: str, jti: str) -> str:
    s = get_settings()
    payload = {"sub": user_id, "jti": jti, "iat": datetime.now(timezone.utc), "exp": datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expire_minutes)}
    return jwt.encode(payload, s.jwt_secret, algorithm="HS256")

def decode_token(token: str) -> dict:
    return jwt.decode(token, get_settings().jwt_secret, algorithms=["HS256"])

def brute_delay(db: Session, ip: str, username: str) -> int:
    """Progressive delay after 5 failures, reset daily (Africa/Douala)."""
    from zoneinfo import ZoneInfo
    tz = ZoneInfo(get_settings().timezone)
    today = datetime.now(tz).date()
    attempts = db.query(LoginAttempt).filter(LoginAttempt.ip == ip, LoginAttempt.username == username, LoginAttempt.success == False).all()
    recent = [a for a in attempts if (a.created_at.replace(tzinfo=timezone.utc).astimezone(tz).date() == today)]
    n = len(recent)
    if n < 5: return 0
    if n < 10: return 5
    return 15 + (n - 10) * 5
