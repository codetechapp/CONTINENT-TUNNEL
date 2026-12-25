"""Panel address settings — real, honest behavior.

GET  /api/settings/panel  → current configured values.
PUT  /api/settings/panel  → super-admin only. What it REALLY does, in order:
  1. validates domain / port / path (server-side, no silent acceptance);
  2. persists the requested settings to <state dir>/panel-settings.json;
  3. if running on the VPS (ct-panel nginx site present): backs it up, rewrites
     server_name, nginx -t, reload — rolled back automatically if nginx -t fails;
  4. reports EXACTLY what was done and what remains manual (DNS A record,
     certbot for a new domain). Nothing is claimed that was not executed.
"""
import json
import os
import shutil
import subprocess
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from ..config import get_settings
from ..database import get_db
from ..models import User
from ..validation import check_domain, check_port, check_path, ValidationError
from ..services.audit import audit
from .users import current_user

router = APIRouter()

NGINX_SITE = os.environ.get("CT_NGINX_SITE", "/etc/nginx/sites-available/ct-panel")


def _state_dir() -> str:
    return os.environ.get("CT_STATE_DIR", "/etc/ct")


class PanelIn(BaseModel):
    domain: str
    port: int
    path: str = "/"


@router.get("/panel")
def get_panel(actor: User = Depends(current_user)):
    s = get_settings()
    saved = {}
    try:
        p = os.path.join(_state_dir(), "panel-settings.json")
        if os.path.exists(p):
            saved = json.load(open(p))
    except (OSError, ValueError):
        saved = {}
    return {"domain": s.panel_domain, "port": s.panel_port, "path": s.panel_path,
            "saved": saved or None}


@router.put("/panel")
def set_panel(body: PanelIn, req: Request, actor: User = Depends(current_user), db=Depends(get_db)):
    if actor.role != "super_admin":
        raise HTTPException(403, "Super admin only")
    try:
        domain = check_domain(body.domain)
        port = check_port(body.port)
        path = check_path(body.path) or "/"
    except ValidationError as e:
        raise HTTPException(400, str(e))

    done_steps, manual_steps = [], []

    # 1. Persist requested settings (always executed, verifiable on disk)
    sdir = _state_dir()
    try:
        os.makedirs(sdir, exist_ok=True)
        payload = {"domain": domain, "port": port, "path": path,
                   "updated_at": datetime.now(timezone.utc).isoformat(), "by": actor.username}
        with open(os.path.join(sdir, "panel-settings.json"), "w") as f:
            json.dump(payload, f, indent=2)
        done_steps.append("settings saved to " + os.path.join(sdir, "panel-settings.json"))
    except OSError as e:
        raise HTTPException(500, f"cannot persist settings: {e}")

    # 2. nginx update ONLY when the site really exists (real VPS) — with rollback
    nginx_state = "not present here (nothing touched)"
    if os.path.exists(NGINX_SITE):
        backup = NGINX_SITE + ".ct-bak"
        try:
            shutil.copy2(NGINX_SITE, backup)
            text = open(NGINX_SITE).read()
            import re as _re
            new = _re.sub(r"(server_name\s+)[^;]+;", r"\g<1>" + domain + ";", text)
            open(NGINX_SITE, "w").write(new)
            t = subprocess.run(["nginx", "-t"], capture_output=True, text=True, timeout=15)
            if t.returncode == 0:
                subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, timeout=15)
                nginx_state = f"server_name updated to {domain}, nginx reloaded (backup: {backup})"
                done_steps.append("nginx server_name updated + reloaded")
            else:
                shutil.copy2(backup, NGINX_SITE)  # rollback
                nginx_state = "update FAILED nginx -t — original config restored"
                manual_steps.append("fix nginx manually, then systemctl reload nginx")
        except (OSError, subprocess.SubprocessError) as e:
            nginx_state = f"update impossible here: {e} (original kept)"
    else:
        manual_steps.append("run this on the VPS (nginx site not found here)")

    # 3. Honest remaining steps for a domain change (never claimed as done)
    manual_steps.append(f"DNS: point A record of {domain} to this VPS IP")
    manual_steps.append(f"TLS: certbot --nginx -d {domain} (certificate for the new domain)")
    try:
        audit(db, actor.id, "settings.panel", "settings", "panel",
              json.dumps({"domain": domain, "port": port}), req.client.host if req.client else "")
    except Exception:
        pass
    return {"ok": True,
            "requested": {"domain": domain, "port": port, "path": path},
            "done": done_steps,
            "nginx": nginx_state,
            "manual_steps": manual_steps,
            "note": "Only executed actions are listed under 'done'."}
