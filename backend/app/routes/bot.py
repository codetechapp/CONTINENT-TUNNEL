"""§11 — bot management (panel/terminal side) + the bot's own action gateway.

Super admin configures: telegram token (encrypted), authorized telegram admins
(mapped to panel accounts), init/rotate the service secret, start/stop/restart
the service, read its logs, test the Telegram API (REAL call, honest result).

The bot process itself authenticates with the service secret (X-Bot-Secret)
and posts {tg_id, action, params}: the backend maps tg_id → panel account and
executes with THAT user's permissions/quotas/anti-duplicates — the same code
paths as the panel (§11: same database, same quotas, no duplicates).
"""
import json
import os
import subprocess
import urllib.request

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import User, Client, VpnConfig
from .. import security
from ..services.audit import audit
from ..services.bot_service import (get_bot_settings, init_secret, verify_secret,
                                    bot_admins, set_bot_admins, actor_for_tg, ACTIONS)
from ..services.protocol_grants import allowed_protocols
from ..services.quotas import remaining_bytes
from ..services.systeminfo import tail_log
from ..config import get_settings
from .users import current_user

router = APIRouter()


def _svc(action: str) -> tuple:
    """Real systemctl control of ct-bot, honest off-VPS."""
    try:
        r = subprocess.run(["systemctl", action, "ct-bot"], capture_output=True, text=True, timeout=20)
        if r.returncode == 0:
            return True, f"ct-bot {action}: done"
        err = (r.stderr or r.stdout).strip()
        if "not found" in err or "System has not been booted" in err or "command not" in err:
            return False, "ct-bot service not available on this host (install on the VPS first)"
        return False, f"systemctl {action} ct-bot failed: {err[:200]}"
    except FileNotFoundError:
        return False, "systemctl not available on this host"
    except Exception as e:  # noqa: BLE001
        return False, str(e)[:200]


class BotConfigIn(BaseModel):
    token: str | None = Field(default=None, max_length=128)
    enabled: bool | None = None
    admins: list | None = None   # [{"tg_id": 123, "user_id": "..."}]


@router.get("/settings")
def bot_settings(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    s = get_bot_settings(db)
    return {"enabled": bool(s.enabled), "has_token": bool(s.token_enc),
            "secret_configured": bool(s.secret_hash), "admins": bot_admins(s)}


@router.put("/settings")
def update_bot_settings(body: BotConfigIn, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    s = get_bot_settings(db)
    if body.token is not None:
        tok = body.token.strip()
        if tok and (":" not in tok or len(tok) < 20):
            raise HTTPException(400, "Invalid bot token format (expected like 123456:ABC-DEF…)")
        s.token_enc = security.encrypt(tok) if tok else None
    if body.enabled is not None:
        if body.enabled and not (s.token_enc or body.token):
            raise HTTPException(400, "Set the bot token before enabling")
        s.enabled = bool(body.enabled)
    if body.admins is not None:
        set_bot_admins(db, body.admins)
    db.commit()
    audit(db, actor.id, "bot.settings", "bot", "main", "{}", req.client.host if req.client else "")
    s = get_bot_settings(db)
    return {"ok": True, "enabled": bool(s.enabled), "has_token": bool(s.token_enc),
            "admins": bot_admins(s)}


@router.post("/init")
def bot_init(req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """Generate/rotate the service secret — shown ONCE (installer writes it to /etc/ct/bot.env)."""
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    secret = init_secret(db)
    audit(db, actor.id, "bot.init_secret", "bot", "main", "{}", req.client.host if req.client else "")
    env_path = os.environ.get("CT_BOT_ENV", "/etc/ct/bot.env")
    written = False
    try:
        os.makedirs(os.path.dirname(env_path), exist_ok=True)
        with open(env_path, "w") as f:
            f.write(f"CT_BOT_SECRET={secret}\n")
        os.chmod(env_path, 0o600)
        written = True
    except OSError:
        written = False
    return {"ok": True, "service_secret": secret, "written_to": env_path if written else None,
            "note": "Shown once, stored as sha256. " +
                    (f"Written to {env_path} (600)." if written else
                     "Could not write the env file here — copy it manually on the VPS.")}


@router.post("/service/{action}")
def bot_service(action: str, req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    if action not in ("start", "stop", "restart"):
        raise HTTPException(400, "Action must be start, stop or restart")
    ok, detail = _svc(action)
    audit(db, actor.id, f"bot.service.{action}", "bot", "main", f'{{"ok":{str(ok).lower()}}}',
          req.client.host if req.client else "")
    if not ok:
        raise HTTPException(400, detail)
    return {"ok": True, "detail": detail}


@router.get("/status")
def bot_status(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    s = get_bot_settings(db)
    try:
        r = subprocess.run(["systemctl", "is-active", "ct-bot"], capture_output=True, text=True, timeout=5)
        service = r.stdout.strip() or "unknown"
    except FileNotFoundError:
        service = "unavailable on this host"
    return {"enabled": bool(s.enabled), "has_token": bool(s.token_enc),
            "secret_configured": bool(s.secret_hash), "service": service,
            "admins": bot_admins(s)}


@router.get("/logs")
def bot_logs(actor: User = Depends(current_user)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    r = tail_log("ct-bot", 80)
    if not r["ok"]:
        raise HTTPException(400, f"Logs unavailable: {r['error']}")
    return {"log": r["log"]}


@router.post("/test")
def bot_test(actor: User = Depends(current_user), db: Session = Depends(get_db)):
    """REAL Telegram API call (getMe) with the stored token — honest result."""
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    s = get_bot_settings(db)
    if not s.token_enc:
        raise HTTPException(400, "No bot token configured")
    try:
        token = security.decrypt(s.token_enc)
    except ValueError:
        raise HTTPException(400, "Stored token cannot be decrypted (key changed?) — set the token again")
    try:
        with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getMe", timeout=10) as r:
            data = json.loads(r.read().decode())
        if data.get("ok"):
            return {"ok": True, "bot": {"username": data["result"].get("username"),
                                        "name": data["result"].get("first_name")}}
        return {"ok": False, "error": f"Telegram API answered: {data}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "error": f"Telegram API unreachable from this host: {str(e)[:200]}"}


@router.get("/token")
def bot_token(req: Request, db: Session = Depends(get_db)):
    """The bot process fetches ITS OWN telegram token with the service secret —
    the token never sits in a world-readable file (§13, §15)."""
    secret = req.headers.get("X-Bot-Secret", "")
    if not verify_secret(db, secret):
        raise HTTPException(403, "Invalid bot service secret")
    s = get_bot_settings(db)
    if not s.token_enc:
        raise HTTPException(400, "No bot token configured — set it from the panel/terminal")
    try:
        return {"token": security.decrypt(s.token_enc)}
    except ValueError:
        raise HTTPException(400, "Stored token cannot be decrypted (key changed?) — set the token again")


# ── the bot's own gateway ────────────────────────────────────────────────────
class BotActionIn(BaseModel):
    tg_id: int
    action: str = Field(max_length=32)
    params: dict = {}


@router.post("/action")
def bot_action(body: BotActionIn, req: Request, db: Session = Depends(get_db)):
    """Executed by the bot process only (service secret). Maps tg_id → panel
    account and runs the SAME logic as the panel (quotas, duplicates, engines)."""
    secret = req.headers.get("X-Bot-Secret", "")
    if not verify_secret(db, secret):
        raise HTTPException(403, "Invalid bot service secret")
    s = get_bot_settings(db)
    if not s.enabled:
        raise HTTPException(403, "Bot is disabled in the panel settings")
    actor = actor_for_tg(db, body.tg_id)
    if not actor:
        raise HTTPException(403, "This Telegram account is not authorized — ask the super administrator")
    if body.action not in ACTIONS:
        raise HTTPException(400, f"Unknown action — allowed: {', '.join(ACTIONS)}")
    p = body.params or {}
    ip = req.client.host if req.client else ""

    if body.action == "summary":
        n_clients = db.query(Client).count() if actor.role == "super_admin" \
            else db.query(Client).filter(Client.created_by == actor.id).count()
        return {"user": actor.username, "role": actor.role, "clients": n_clients,
                "quota_remaining_bytes": remaining_bytes(actor),
                "protocols": allowed_protocols(db, actor)}
    if body.action == "protocols":
        cfgs = _visible_configs(db, actor)
        return {"configs": [{"id": c.id, "name": c.name} for c in cfgs],
                "creation_wired": [x for x in ["SSH", "UDP-Custom", "ZiVPN", "VLESS", "VMess", "Trojan"]
                                   if x in allowed_protocols(db, actor)]}
    if body.action == "clients":
        q = db.query(Client)
        if actor.role != "super_admin":
            q = q.filter(Client.created_by == actor.id)
        items = q.order_by(Client.created_at.desc()).limit(30).all()
        return {"items": [{"username": c.username, "status": c.status,
                           "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                           "quota_bytes": c.quota_bytes, "used_bytes": c.used_bytes} for c in items]}
    if body.action == "users":
        from ..services.hierarchy import visible_user_ids
        ids = visible_user_ids(db, actor)
        q = db.query(User)
        if ids is not None:
            q = q.filter(User.id.in_(ids))
        return {"items": [{"username": u.username, "role": u.role, "status": u.status}
                          for u in q.order_by(User.username).limit(50).all()]}
    if body.action == "stats":
        q = db.query(Client)
        if actor.role != "super_admin":
            q = q.filter(Client.created_by == actor.id)
        items = q.all()
        return {"clients": len(items),
                "used_bytes_total": sum(c.used_bytes or 0 for c in items),
                "quota_bytes_total": sum(c.quota_bytes or 0 for c in items)}

    # ── mutations: reuse the EXACT route logic (same quotas/duplicates/engines)
    c = None
    if body.action in ("suspend_client", "resume_client", "delete_client", "renew_client", "quota_client"):
        uname = str(p.get("username", ""))
        c = db.query(Client).filter(Client.username == uname).first()
        if not c:
            raise HTTPException(404, f"Client '{uname}' not found")
    if body.action == "create_client":
        from .clients import CreateClientIn, create_client
        try:
            cin = CreateClientIn(username=str(p.get("username", "")), config_id=str(p.get("config_id", "")),
                                 days=int(p.get("days", 30)), quota_gb=int(p.get("quota_gb", 0)),
                                 password=p.get("password"), connection_type=p.get("connection_type"),
                                 transport=p.get("transport"), path=p.get("path"),
                                 security=p.get("security"), sni=p.get("sni"),
                                 node_id=p.get("node_id"))
        except (TypeError, ValueError) as e:
            raise HTTPException(400, f"Invalid parameters: {e}")
        res = create_client(cin, _FakeReq(ip), actor, db)
        audit(db, actor.id, "bot.client.create", "client", res.get("id", ""), "{}", ip)
        return {"ok": True, "created": {k: res.get(k) for k in ("username", "uri", "expires_at", "quota_bytes")}}
    if body.action == "suspend_client":
        from .clients import suspend_client
        res = suspend_client(c.id, _FakeReq(ip), actor, db)
        return {"ok": True, **res}
    if body.action == "resume_client":
        from .clients import resume_client
        res = resume_client(c.id, _FakeReq(ip), actor, db)
        return {"ok": True, **res}
    if body.action == "delete_client":
        from .clients import delete_client
        res = delete_client(c.id, _FakeReq(ip), actor, db)
        return {"ok": True, **res}
    if body.action == "renew_client":
        from .clients import renew
        days = int(p.get("days", 30))
        res = renew(c.id, days, _FakeReq(ip), actor, db)
        return {"ok": True, **res}
    if body.action == "quota_client":
        from .clients import QuotaIn, edit_quota
        res = edit_quota(c.id, QuotaIn(quota_gb=int(p.get("quota_gb", 0))), _FakeReq(ip), actor, db)
        return {"ok": True, **res}
    raise HTTPException(400, "Unhandled action")


def _visible_configs(db: Session, actor: User):
    from ..models import Assignment
    cfgs = db.query(VpnConfig).all()
    if actor.role == "super_admin":
        return cfgs
    assigned = {a.config_id for a in db.query(Assignment).filter(Assignment.user_id == actor.id).all()}
    return [c for c in cfgs if c.id in assigned]


class _FakeReq:
    """Minimal request stand-in carrying the real client IP for audit logs."""
    def __init__(self, ip: str):
        self.client = type("c", (), {"host": ip})()
        self.headers = {}
