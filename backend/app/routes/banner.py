"""SSH login banner: real usage from DB. Used by /etc/issue.d or motd hook.
GET /api/banner?user=X → only if user exists; no other data exposed."""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session
from ..database import get_db
from ..services.traffic import usage_summary

router = APIRouter()

@router.get("")
def banner(user: str, db: Session = Depends(get_db)):
    if not user or len(user) > 128:
        raise HTTPException(400, "bad user")
    s = usage_summary(db, user)
    if not s:
        # Unknown user: generic line, never leak existence details
        return Response(content="Welcome.\n", media_type="text/plain")
    return Response(
        content=f"Username : {s['username']}\nUsage    : {s['display']}\n",
        media_type="text/plain")
