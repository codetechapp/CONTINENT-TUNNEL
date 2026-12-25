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
from ..models import User, Client, VpnConfig, BotAccessRequest, BotUser, Assignment
from datetime import datetime, timezone
from .. import security
from ..services.audit import audit
from ..services.bot_service import (get_bot_settings, init_secret, verify_secret,
                                    bot_admins, set_bot_admins, actor_for_tg, ACTIONS,
                                    PRE_AUTH_ACTIONS, grant_bot_access, super_admin_tg_ids)
from ..services.protocol_grants import allowed_protocols
from ..services.quotas import remaining_bytes
from ..services.systeminfo import tail_log
from ..config import get_settings
from ..errors import safe_http_error, safe_error_payload, is_local_terminal_request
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
def bot_status(req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    s = get_bot_settings(db)
    status_extra = {}
    try:
        r = subprocess.run(["systemctl", "is-active", "ct-bot"], capture_output=True, text=True, timeout=5)
        raw_status = r.stdout.strip()
        known = {"active", "inactive", "failed", "activating", "deactivating", "unknown"}
        if not raw_status and r.returncode == 0:
            service = "unknown"
        elif raw_status in known:  # nonzero is normal for inactive/failed units
            service = raw_status
        else:
            safe = safe_error_payload("unexpected", "Bot service status is unavailable.",
                                      r.stderr or raw_status or "unknown status", req)
            service = "unavailable"
            status_extra = {"service_error": safe["error"], "error_code": safe["error_code"],
                            "incident_id": safe["incident_id"]}
    except FileNotFoundError:
        service = "unavailable"
    return {"enabled": bool(s.enabled), "has_token": bool(s.token_enc),
            "secret_configured": bool(s.secret_hash), "service": service,
            "admins": bot_admins(s), **status_extra}


@router.get("/logs")
def bot_logs(req: Request, actor: User = Depends(current_user)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    r = tail_log("ct-bot", 80)
    if not is_local_terminal_request(req):
        raise safe_http_error(403, "permission",
            "Raw service logs are available only in the VPS terminal.",
            r.get("log") or r.get("error") or "log unavailable", req)
    if not r["ok"]:
        # The terminal is directly connected to the VPS and may show details.
        raise HTTPException(400, f"Logs unavailable: {r['error']}")
    return {"log": r["log"]}


@router.post("/test")
def bot_test(req: Request, actor: User = Depends(current_user), db: Session = Depends(get_db)):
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
        return safe_error_payload("unexpected", "The Telegram API test failed.", data, req)
    except Exception as e:  # noqa: BLE001
        return safe_error_payload("unexpected", "The Telegram API could not be reached.", e, req)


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
    if body.action not in ACTIONS:
        raise HTTPException(400, f"Unknown action — allowed: {', '.join(ACTIONS)}")
    p = body.params or {}
    ip = req.client.host if req.client else ""

    # §2.1 — access requests work BEFORE the telegram id is mapped to an account
    if body.action == "register_start":
        # §8.2 — record the FIRST start of this telegram user, once only
        return _register_start(body.tg_id, p, db)
    if body.action in PRE_AUTH_ACTIONS:
        return _access_request_action(body.action, body.tg_id, p, db, ip)

    actor = actor_for_tg(db, body.tg_id)
    if not actor:
        # string detail (API compatibility): the bot detects "not authorized"
        # and shows the request-access button flow instead of a raw error
        raise HTTPException(403, "not authorized: this Telegram account cannot use the service — "
                                 "ask for access from the bot")

    if body.action == "summary":
        n_clients = db.query(Client).count() if actor.role == "super_admin" \
            else db.query(Client).filter(Client.created_by == actor.id).count()
        return {"user": actor.username, "role": actor.role, "clients": n_clients,
                "quota_remaining_bytes": remaining_bytes(actor),
                "protocols": allowed_protocols(db, actor),
                "permissions": _permissions(db, actor)}
    if body.action == "protocols":
        cfgs = _visible_configs(db, actor)
        return {"configs": [{"id": c.id, "name": c.name, "protocol": c.protocol,
                             "transport": c.transport, "path": c.path, "ports": c.ports}
                            for c in cfgs],
                "protocols": sorted({c.protocol for c in cfgs}),
                "creation_wired": [x for x in ["SSH", "UDP-Custom", "ZiVPN", "VLESS", "VMess", "Trojan"]
                                   if x in allowed_protocols(db, actor)]}
    if body.action == "clients":
        from .clients import _effective_status
        q = db.query(Client)
        if actor.role != "super_admin":
            q = q.filter(Client.created_by == actor.id)
        proto = str(p.get("protocol") or "")
        if proto:
            ids = [c.id for c in db.query(VpnConfig).filter(VpnConfig.protocol == proto).all()]
            q = q.filter(Client.config_id.in_(ids))
        total = q.count()
        page = max(1, int(p.get("page", 1) or 1))
        per = min(max(1, int(p.get("per", 8) or 8)), 20)
        items = q.order_by(Client.created_at.desc()).offset((page - 1) * per).limit(per).all()
        out = []
        for c in items:
            cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
            out.append({"id": c.id, "username": c.username, "status": _effective_status(c),
                        "protocol": cfg.protocol if cfg else "—", "config": cfg.name if cfg else "—",
                        "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                        "quota_bytes": c.quota_bytes, "used_bytes": c.used_bytes})
        return {"items": out, "total": total, "page": page, "per": per}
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

    if body.action == "client_detail":
        from .clients import _effective_status
        uname = str(p.get("username", ""))
        c = db.query(Client).filter((Client.id == uname) | (Client.username == uname)).first()
        if not c:
            raise HTTPException(404, f"Client '{uname}' not found")
        if actor.role != "super_admin" and c.created_by != actor.id:
            raise HTTPException(403, "Not in your branch")
        cfg = db.query(VpnConfig).filter(VpnConfig.id == c.config_id).first()
        return {"id": c.id, "username": c.username,
                "protocol": cfg.protocol if cfg else None, "config": cfg.name if cfg else None,
                "status": _effective_status(c),
                "quota_bytes": c.quota_bytes or 0, "used_bytes": c.used_bytes or 0,
                "remaining_bytes": max(0, (c.quota_bytes or 0) - (c.used_bytes or 0)),
                "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                "created_at": c.created_at.isoformat() if c.created_at else None}

    if body.action == "bot_users":
        if actor.role != "super_admin":
            raise HTTPException(403, "Super admin only")
        rows = db.query(BotUser).order_by(BotUser.first_seen_at.desc()).limit(200).all()
        mapping = {int(a["tg_id"]): a.get("username") for a in bot_admins(get_bot_settings(db))
                   if a.get("tg_id") is not None}
        return {"items": [{"tg_id": r.tg_id, "username": r.username, "first_name": r.first_name,
                           "first_seen_at": r.first_seen_at.isoformat() if r.first_seen_at else None,
                           "authorized": bool(mapping.get(r.tg_id)) or bool(r.authorized),
                           "account": mapping.get(r.tg_id)} for r in rows]}

    if body.action == "access_requests":
        if actor.role != "super_admin":
            raise HTTPException(403, "Super admin only")
        rows = db.query(BotAccessRequest).filter(BotAccessRequest.status == "pending") \
            .order_by(BotAccessRequest.created_at.asc()).all()
        return {"items": [{"id": r.id, "tg_id": r.tg_id, "tg_username": r.tg_username,
                           "message": r.message,
                           "created_at": r.created_at.isoformat() if r.created_at else None}
                          for r in rows]}

    if body.action == "access_accounts":
        if actor.role != "super_admin":
            raise HTTPException(403, "Super admin only")
        users = db.query(User).filter(User.role != "client", User.status == "active") \
            .order_by(User.username).all()
        return {"items": [{"id": u.id, "username": u.username, "role": u.role} for u in users]}

    if body.action == "access_decide":
        if actor.role != "super_admin":
            raise HTTPException(403, "Super admin only")
        rid = str(p.get("request_id", ""))
        decision = str(p.get("decision", ""))
        r = db.query(BotAccessRequest).filter(BotAccessRequest.id == rid).first()
        if not r:
            raise HTTPException(404, "Access request not found")
        if r.status != "pending":
            raise HTTPException(400, "This request was already handled")
        if decision == "refuse":
            r.status = "refused"
        elif decision == "accept":
            u = db.query(User).filter(User.id == str(p.get("user_id", ""))).first()
            if not u or u.role == "client" or u.status != "active":
                raise HTTPException(400, "Choose a valid active panel account for this user")
            if not grant_bot_access(db, r.tg_id, u):
                raise HTTPException(400, "Could not grant access to this account")
            r.status = "accepted"
        else:
            raise HTTPException(400, "Decision must be accept or refuse")
        r.handled_by = actor.id
        r.handled_at = datetime.now(timezone.utc)
        db.commit()
        audit(db, actor.id, "bot.access_decide", "bot_access_request", r.id,
              f'{{"tg_id":{r.tg_id},"decision":"{decision}"}}', ip)
        return {"ok": True, "status": r.status, "tg_id": r.tg_id}

    if body.action == "create_account":
        # §2.2 — dynamic menus: account creation with the SAME role/quota/
        # attribution rules as the panel (never a parallel bot-only logic)
        from .users import CreateUserIn, create_user as create_user_route
        try:
            cin = CreateUserIn(username=str(p.get("username", "")),
                               password=str(p.get("password", "")),
                               role=str(p.get("role", "")),
                               days=int(p.get("days", 30)),
                               quota_gb=p.get("quota_gb"),
                               can_create_sub=False,
                               config_ids=p.get("config_ids"),
                               node_ids=p.get("node_ids"))
        except (TypeError, ValueError) as e:
            raise HTTPException(400, f"Invalid parameters: {e}")
        res = create_user_route(cin, _FakeReq(ip), actor, db)
        audit(db, actor.id, "bot.account.create", "user", res.get("id", ""), "{}", ip)
        return {"ok": True, "created": res}

    # ── mutations: reuse the EXACT route logic (same quotas/duplicates/engines)
    c = None
    if body.action in ("suspend_client", "resume_client", "delete_client", "renew_client", "quota_client"):
        uname = str(p.get("username", ""))
        c = db.query(Client).filter((Client.id == uname) | (Client.username == uname)).first()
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


def _permissions(db: Session, actor: User) -> dict:
    """Real capabilities of the actor — the bot builds its buttons ONLY from
    this (a reseller never sees super-admin buttons)."""
    from ..services.hierarchy import can_create_role
    roles = [r for r in ("admin", "reseller", "sub_reseller") if can_create_role(actor, r)]
    cfgs = _visible_configs(db, actor)
    protos = allowed_protocols(db, actor)
    return {"role": actor.role, "can_create_sub": bool(actor.can_create_sub),
            "creatable_roles": roles,
            "can_manage_configs": actor.role == "super_admin",
            "can_manage_nodes": actor.role == "super_admin",
            "can_manage_bot": actor.role == "super_admin",
            "can_view_users": actor.role != "client",
            "can_create_clients": bool(cfgs) and bool(protos),
            "config_count": len(cfgs), "protocols": protos}


def _register_start(tg_id: int, p: dict, db: Session):
    """Idempotent first-start registration. The tg_id PRIMARY KEY plus the
    IntegrityError fallback guarantee ONE row and ONE notification per user,
    even with simultaneous /start events or a bot restart."""
    from sqlalchemy.exc import IntegrityError
    tg = int(tg_id)
    username = str(p.get("username", "") or "")[:128]
    first_name = str(p.get("first_name", "") or "")[:128]
    u = db.query(BotUser).filter(BotUser.tg_id == tg).first()
    is_new = u is None
    if is_new:
        u = BotUser(tg_id=tg, username=username, first_name=first_name)
        db.add(u)
    else:
        u.username = username or u.username
        u.first_name = first_name or u.first_name
        u.last_seen_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()  # simultaneous registration: the other transaction won
        u = db.query(BotUser).filter(BotUser.tg_id == tg).first()
        is_new = False
    actor = actor_for_tg(db, tg)
    if u is not None and bool(u.authorized) != (actor is not None):
        u.authorized = actor is not None
        db.commit()
    return {"ok": True, "is_new": is_new, "authorized": actor is not None,
            "notify": super_admin_tg_ids(db) if is_new else [],
            "user": {"tg_id": tg, "username": u.username if u else username,
                     "first_name": u.first_name if u else first_name,
                     "first_seen_at": u.first_seen_at.isoformat() if u and u.first_seen_at else None}}


def _access_request_action(action: str, tg_id: int, p: dict, db: Session, ip: str):
    """§2.1 — unauthorized Telegram users can ask for access (their own
    message), and check the status of their request. No account needed."""
    if action == "access_status":
        r = db.query(BotAccessRequest).filter(BotAccessRequest.tg_id == int(tg_id)) \
            .order_by(BotAccessRequest.created_at.desc()).first()
        return {"status": r.status if r else "none"}
    message = str(p.get("message", "")).strip()
    if not message:
        raise HTTPException(400, "Write a message for the administrator first")
    if len(message) > 2000:
        raise HTTPException(400, "Message too long (2000 characters max)")
    existing = db.query(BotAccessRequest).filter(BotAccessRequest.tg_id == int(tg_id),
                                                 BotAccessRequest.status == "pending").first()
    if existing:
        return {"ok": True, "status": "pending", "request_id": existing.id, "notify": [],
                "note": "Your request is already pending — the administrator will review it"}
    r = BotAccessRequest(tg_id=int(tg_id), tg_username=str(p.get("username", ""))[:128],
                         message=message)
    db.add(r)
    db.commit()
    audit(db, None, "bot.access_request", "bot_access_request", r.id,
          f'{{"tg_id":{int(tg_id)}}}', ip)
    return {"ok": True, "status": "pending", "request_id": r.id,
            "notify": super_admin_tg_ids(db)}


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
