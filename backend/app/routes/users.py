from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel
from datetime import datetime, timezone, timedelta
from ..database import get_db
from ..models import User
from ..auth import hash_password, decode_token
from ..services.hierarchy import visible_user_ids, can_create_role
from ..services.durations import check_create_duration
from ..services.quotas import allocate

router = APIRouter()

def current_user(req: Request, db: Session = Depends(get_db)) -> User:
    tok = req.headers.get("Authorization", "").replace("Bearer ", "")
    if not tok: raise HTTPException(401, "Missing token")
    try: payload = decode_token(tok)
    except Exception: raise HTTPException(401, "Invalid token")
    u = db.query(User).filter(User.id == payload["sub"]).first()
    if not u or u.status != "active": raise HTTPException(401, "Inactive user")
    return u

class CreateUserIn(BaseModel):
    username: str
    password: str
    role: str
    days: int = 30
    quota_gb: int | None = None
    can_create_sub: bool = False

@router.post("/")
def create_user(body: CreateUserIn, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if "@" not in body.username: raise HTTPException(400, "Username must contain @")
    if len(body.password) < 6: raise HTTPException(400, "Password min 6")
    if db.query(User).filter(User.username == body.username).first(): raise HTTPException(400, "Username exists")
    if not can_create_role(actor, body.role): raise HTTPException(403, "Not allowed to create this role")
    ok, err = check_create_duration(actor.role, body.days)
    if not ok: raise HTTPException(400, err)
    # Only super_admin can grant can_create_sub
    can_sub = body.can_create_sub if actor.role == "super_admin" else False
    quota_bytes = int(body.quota_gb * 1024**3) if body.quota_gb else None
    # Atomic quota reservation for the new user (from actor's pool)
    if quota_bytes and actor.role != "super_admin":
        ok2, err2 = allocate(db, actor, quota_bytes)
        if not ok2: raise HTTPException(400, err2)
    u = User(username=body.username, password_hash=hash_password(body.password), role=body.role,
             parent_id=actor.id, can_create_sub=can_sub, quota_bytes=quota_bytes,
             expires_at=datetime.now(timezone.utc) + timedelta(days=body.days))
    db.add(u); db.commit()
    return {"id": u.id, "username": u.username, "role": u.role}

@router.get("/")
def list_users(q: str = "", role: str = "", status: str = "", page: int = 1, per: int = 20,
               actor: User = Depends(current_user), db: Session = Depends(get_db)):
    ids = visible_user_ids(db, actor)
    query = db.query(User)
    if ids is not None: query = query.filter(User.id.in_(ids))
    if q: query = query.filter(User.username.ilike(f"%{q}%"))
    if role: query = query.filter(User.role == role)
    if status: query = query.filter(User.status == status)
    total = query.count()
    items = query.offset((page-1)*per).limit(per).all()
    return {"total": total, "page": page, "items": [{"id": x.id, "username": x.username, "role": x.role, "status": x.status} for x in items]}

@router.patch("/{user_id}/role")
def change_role(user_id: str, role: str, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin": raise HTTPException(403, "Super admin only")
    u = db.query(User).filter(User.id == user_id).first()
    if not u: raise HTTPException(404, "Not found")
    if role not in ("admin", "reseller", "sub_reseller"): raise HTTPException(400, "Invalid role")
    u.role = role; db.commit()
    return {"ok": True}
