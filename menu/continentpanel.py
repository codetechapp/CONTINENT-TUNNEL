#!/usr/bin/env python3
"""CONTINENT TUNNEL - Panel web (bleu ocean, SPA dynamique).

Meme backend que le terminal et le bot Telegram (module continent_core).
Ecoute sur 127.0.0.1:8787 derriere nginx en HTTPS (port 443).
"""
import json
import os
import secrets
import sys
import threading
import time
import traceback
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(BASE_DIR, "modules"), os.path.join(BASE_DIR, "lib"),
           "/opt/continent/lib", os.environ.get("CONTINENT_LIB", "")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import backup_core
import configs_core
import continent_core as core
import ports_core
import store
import telegram_api
import xray_conf

SESSION_TTL = 8 * 3600
_lock = threading.Lock()
_sessions = {}
_panel_port = 8787


def _panel_cfg_path():
    return os.path.join(store.PANEL_DATA_DIR, "config.json")


def _load_panel_cfg():
    try:
        with open(_panel_cfg_path(), "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"port": 8787}


def new_session(username):
    token = secrets.token_urlsafe(32)
    with _lock:
        nowt = time.time()
        for t in [k for k, v in _sessions.items() if v["exp"] < nowt]:
            del _sessions[t]
        _sessions[token] = {"user": username, "exp": nowt + SESSION_TTL}
    return token


def drop_session(token):
    with _lock:
        _sessions.pop(token, None)


def get_session(token):
    if not token:
        return None
    with _lock:
        s = _sessions.get(token)
        if not s:
            return None
        if s["exp"] < time.time():
            del _sessions[token]
            return None
        user = s["user"]
    try:
        u = store.get_user(user)
    except Exception:
        return None
    if not u or u.get("status", "active") != "active":
        drop_session(token)
        return None
    return u


def _actor(sess_user):
    return {"username": sess_user["username"], "role": sess_user["role"],
            "status": sess_user.get("status", "active"),
            "expires_at": sess_user.get("expires_at")}


# ---------------------------------------------------------------------------
# Actions API
# ---------------------------------------------------------------------------

def do_action(user, action, data):
    actor = _actor(user)
    if action == "profile":
        u = store.get_user(user["username"])
        return True, {
            "username": u["username"], "role": u["role"], "parent": u["parent"],
            "expires_at": u["expires_at"], "max_days": u["max_days"],
            "quota": store.quota_summary(u["username"]),
        }
    if action == "password_change":
        return core.change_password(user["username"], data.get("old_password"),
                                    data.get("new_password", ""))
    if action == "dashboard":
        return core.dashboard(actor)
    if action == "catalog":
        return True, core.protocol_catalog()
    if action == "accounts_list":
        return core.list_accounts(actor, proto=data.get("proto") or None,
                                  search=data.get("search") or None,
                                  status=data.get("status") or None,
                                  config_id=data.get("config_id") or None)
    if action == "account_detail":
        return core.account_detail(actor, data.get("proto", ""), data.get("username", ""),
                                   data.get("config_id") or None)
    if action == "account_create":
        qmb = data.get("quota_mb") or 0
        try:
            qbytes = int(float(qmb) * 1024 * 1024) if qmb else 0
        except Exception:
            return False, "Quota traffic invalide."
        return core.create_account(actor, data.get("proto", ""), data.get("username", ""),
                                   data.get("days"), password=data.get("password"),
                                   config_id=data.get("config_id") or None,
                                   quota_bytes=qbytes, note=data.get("note", ""))
    if action == "account_renew":
        return core.renew_account(actor, data.get("proto", ""), data.get("username", ""),
                                  data.get("days"), config_id=data.get("config_id") or None)
    if action == "account_delete":
        return core.delete_account(actor, data.get("proto", ""), data.get("username", ""),
                                   data.get("config_id") or None)
    if action == "account_suspend":
        return core.suspend_account(actor, data.get("proto", ""), data.get("username", ""),
                                    data.get("config_id") or None, data.get("reason", ""))
    if action == "account_resume":
        return core.resume_account(actor, data.get("proto", ""), data.get("username", ""),
                                   data.get("config_id") or None)
    if action == "account_quota":
        qmb = data.get("quota_mb")
        try:
            qbytes = int(float(qmb) * 1024 * 1024) if qmb not in (None, "") else 0
        except Exception:
            return False, "Quota traffic invalide."
        return core.set_account_quota(actor, data.get("proto", ""), data.get("username", ""),
                                      qbytes, data.get("config_id") or None)
    if action == "account_password":
        return core.reset_account_password(actor, data.get("proto", ""), data.get("username", ""),
                                           data.get("password", ""), data.get("config_id") or None)
    if action == "configs_list":
        return core.list_configs(actor)
    if action == "config_save":
        return core.config_save(actor, data)
    if action == "config_path":
        return core.config_set_path(actor, data.get("id"), data.get("path", ""))
    if action == "config_toggle":
        return core.config_toggle(actor, data.get("id"), bool(data.get("enabled")))
    if action == "config_delete":
        return core.config_delete(actor, data.get("id"), bool(data.get("force")))
    if action == "ports_list":
        return core.port_matrix(actor)
    if action == "port_check":
        return core.check_port(actor, data.get("port"), data.get("proto", "tcp"),
                               data.get("listen", "0.0.0.0"))
    if action == "dropbear_set":
        return core.set_dropbear_ports(actor, data.get("ports", ""))
    if action == "domain_set":
        return core.set_domain(actor, data.get("domain", ""))
    if action == "cert_info":
        return core.cert_status(actor)
    if action == "cert_issue":
        return core.cert_ensure(actor, data.get("domain") or None)
    if action == "cert_renew":
        return core.cert_renew(actor)
    if action == "status":
        return core.system_status(actor)
    if action == "service_action":
        return core.service_action(actor, data.get("service", ""), data.get("op", "status"))
    if action == "logs_get":
        return core.read_logs(actor, data.get("kind", "xray"), data.get("lines", 80))
    if action == "audit_list":
        if user["role"] not in ("owner", "admin"):
            raise PermissionError("Acces refuse.")
        return True, store.list_audit(int(data.get("limit") or 200))
    if action == "users_list":
        return core.list_panel_users(actor)
    if action == "user_create":
        return core.admin_create_user(actor, data)
    if action == "user_update":
        return core.admin_update_user(actor, data.get("username", ""), data)
    if action == "user_delete":
        return core.admin_delete_user(actor, data.get("username", ""))
    if action == "subreseller_create":
        return core.reseller_create_sub(actor, data)
    if action == "panel_info":
        return core.panel_info(actor)
    if action == "backups_list":
        return backup_core.list_backups(actor)
    if action == "backup_create":
        ok, res = backup_core.create_backup(actor, passphrase=data.get("passphrase") or None,
                                            note=data.get("note", ""))
        return ok, res
    if action == "backup_restore":
        name = os.path.basename(str(data.get("name", "")))
        path = os.path.join(store.BACKUP_DIR, name)
        if not name or not os.path.isfile(path):
            return False, "Archive introuvable."
        return backup_core.restore_backup(actor, path, passphrase=data.get("passphrase") or None)
    if action == "tg_users":
        return core.tg_list(actor, data.get("search") or None)
    if action == "tg_authorize":
        return core.tg_authorize(actor, data.get("tg_id"), bool(data.get("authorize", True)),
                                 data.get("link_user") or None)
    if action == "tg_requests":
        return core.list_access_requests(actor, data.get("status", "pending"))
    if action == "tg_request_resolve":
        ok, res = core.resolve_access_request(actor, data.get("id"), bool(data.get("accept")))
        return ok, res
    if action in ("conv_list", "conv_open", "conv_close", "conv_messages", "conv_send"):
        if action == "conv_list":
            return core.conv_list(actor, data.get("search") or None)
        if action == "conv_open":
            ok, res = core.conv_open(actor, data.get("tg_id"))
            return ok, res
        if action == "conv_close":
            return core.conv_close(actor, data.get("conv_id"))
        if action == "conv_messages":
            return core.conv_messages(actor, data.get("conv_id"))
        if action == "conv_send":
            ok, c = core.conv_can_send(actor, data.get("conv_id"))
            if not ok:
                return False, c
            text = str(data.get("text", "")).strip()
            if not text:
                return False, "Message vide."
            sent, desc = telegram_api.send_message(c["tg_id"], text, parse_mode=None)
            core.conv_record(c["tg_id"], "out", actor["username"], text,
                             delivered=bool(sent), conv_id=c["id"])
            if not sent:
                low = desc.lower()
                if any(x in low for x in ("bloque", "blocked", "forbidden", "403", "deactivated",
                                          "chat not found", "user is deactivated")):
                    core.tg_mark_blocked(c["tg_id"], True)
                store.audit(actor["username"], actor["role"], "tg_message", str(c["tg_id"]),
                            "echec", desc)
                return False, "Envoi echoue: %s" % desc
            store.audit(actor["username"], actor["role"], "tg_message", str(c["tg_id"]), "ok")
            return True, "Message envoye."
    if action == "tg_mark_blocked":
        if not core.can(actor["role"], "telegram.manage"):
            raise PermissionError("Acces refuse.")
        core.tg_mark_blocked(data.get("tg_id"), bool(data.get("blocked")))
        store.audit(actor["username"], actor["role"], "tg_mark_blocked", str(data.get("tg_id")),
                    "ok")
        return True, "Statut mis a jour."
    if action == "license_status":
        import license_core
        res = license_core.cached_status()
        return True, res
    if action == "license_check":
        import license_core
        res = license_core.check(force_remote=True)
        if res.get("uninstall_due"):
            _ok, msg = license_core.maybe_auto_uninstall(res)
            res["auto_uninstall"] = msg
        store.audit(actor["username"], actor["role"], "license_check", res.get("status", ""),
                    "ok" if res.get("valid") else "echec", res.get("message", "")[:200])
        return True, res
    if action == "update_status":
        return core.update_status(actor, fetch=True)
    if action == "update_apply":
        core._require(actor, "*")
        import update_core
        ok_u, msg = update_core.auto_update()
        store.audit(actor["username"], actor["role"], "update_apply", "", "ok" if ok_u else "echec", msg[:200])
        return ok_u, msg
    raise ValueError("Action inconnue.")


# ---------------------------------------------------------------------------
# Page HTML/CSS/JS
# ---------------------------------------------------------------------------

PAGE = r"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>CONTINENT TUNNEL — Panel</title>
<style>
:root{
  --deep:#075985;--ocean:#0369a1;--wave:#0284c7;--sky:#0ea5e9;--foam:#7dd3fc;
  --ink:#083344;--muted:#3b6b82;--card:rgba(255,255,255,.82);--line:rgba(2,105,161,.18);
  --ok:#0d9488;--warn:#d97706;--danger:#dc2626;--radius:18px;
}
*{box-sizing:border-box}
html,body{margin:0;min-height:100%;font-family:"Segoe UI",system-ui,-apple-system,sans-serif;color:var(--ink)}
body{
  background:
    radial-gradient(circle at 12% 18%,rgba(255,255,255,.85) 0 2px,transparent 3px),
    radial-gradient(circle at 86% 12%,rgba(255,255,255,.55) 0 3px,transparent 4px),
    radial-gradient(circle at 70% 78%,rgba(255,255,255,.45) 0 2px,transparent 3px),
    radial-gradient(circle at 24% 84%,rgba(255,255,255,.5) 0 3px,transparent 4px),
    radial-gradient(ellipse at 20% 0%,#eaf9ff 0%,transparent 55%),
    radial-gradient(ellipse at 100% 100%,#8fd7ff 0%,transparent 55%),
    linear-gradient(150deg,#f2fbff 0%,#d7f1ff 32%,#b2e2ff 64%,#7fcdf5 100%);
  background-attachment:fixed;min-height:100vh;
}
body::before{
  content:"";position:fixed;inset:0;pointer-events:none;opacity:.35;
  background-image:radial-gradient(rgba(255,255,255,.9) 1px,transparent 1.4px);
  background-size:26px 26px;mix-blend-mode:soft-light;
}
.hidden{display:none!important}
button{font-family:inherit}
.btn{
  border:0;border-radius:14px;padding:9px 16px;font-weight:600;font-size:14px;cursor:pointer;
  color:#fff;background:linear-gradient(135deg,#0ea5e9,#0369a1);
  box-shadow:0 4px 14px rgba(3,105,161,.28);transition:transform .15s,box-shadow .15s,filter .15s;
}
.btn:hover{transform:translateY(-1px);box-shadow:0 7px 18px rgba(3,105,161,.34);filter:saturate(1.1)}
.btn:active{transform:translateY(0)}
.btn.sm{padding:6px 11px;font-size:12.5px;border-radius:11px}
.btn.ghost{background:rgba(255,255,255,.7);color:var(--ocean);border:1px solid var(--line);box-shadow:none}
.btn.ghost:hover{background:#fff}
.btn.danger{background:linear-gradient(135deg,#f87171,#b91c1c)}
.btn.teal{background:linear-gradient(135deg,#2dd4bf,#0f766e)}
.btn.amber{background:linear-gradient(135deg,#fbbf24,#b45309)}
.btn:disabled{opacity:.55;cursor:not-allowed;transform:none}
input,select,textarea{
  font-family:inherit;font-size:14px;color:var(--ink);background:rgba(255,255,255,.88);
  border:1px solid rgba(2,105,161,.25);border-radius:13px;padding:10px 12px;outline:none;
  transition:border-color .15s,box-shadow .15s;width:100%;
}
input:focus,select:focus,textarea:focus{border-color:var(--sky);box-shadow:0 0 0 3px rgba(14,165,233,.18)}
label.field{display:flex;flex-direction:column;gap:5px;font-size:12.5px;color:var(--muted);font-weight:600}
.login-wrap{min-height:100vh;display:flex;align-items:center;justify-content:center;padding:24px}
.login-card{
  width:100%;max-width:420px;background:var(--card);backdrop-filter:blur(14px);
  border:1px solid rgba(255,255,255,.8);border-radius:26px;padding:34px 30px;
  box-shadow:0 20px 60px rgba(3,105,161,.22);
}
.login-card .logo{width:64px;height:64px;border-radius:22px;display:grid;place-items:center;font-size:30px;
  background:linear-gradient(135deg,#38bdf8,#0369a1);color:#fff;margin:0 auto 12px;box-shadow:0 10px 24px rgba(3,105,161,.35)}
.login-card h1{font-size:21px;text-align:center;margin:0 0 2px;letter-spacing:.4px}
.login-card p.sub{text-align:center;color:var(--muted);font-size:13px;margin:0 0 22px}
.layout{display:flex;min-height:100vh}
.sidebar{
  width:252px;flex-shrink:0;padding:22px 14px;display:flex;flex-direction:column;gap:14px;
  background:linear-gradient(180deg,rgba(7,89,133,.96) 0%,rgba(3,105,161,.94) 45%,rgba(14,165,233,.9) 100%);
  color:#e0f2fe;box-shadow:4px 0 24px rgba(3,105,161,.18);position:sticky;top:0;height:100vh;overflow:auto;
}
.brand{display:flex;align-items:center;gap:10px;padding:4px 8px 10px}
.brand .mark{width:42px;height:42px;border-radius:14px;display:grid;place-items:center;font-size:20px;
  background:linear-gradient(135deg,#7dd3fc,#0ea5e9);color:#083344;box-shadow:0 6px 16px rgba(0,0,0,.2)}
.brand b{display:block;font-size:14.5px;letter-spacing:.3px}
.brand small{opacity:.8;font-size:11px;letter-spacing:1px}
nav{display:flex;flex-direction:column;gap:4px}
nav button{
  display:flex;align-items:center;gap:10px;width:100%;text-align:left;border:0;cursor:pointer;
  background:transparent;color:#e0f2fe;padding:10px 12px;border-radius:13px;font-size:13.5px;font-weight:600;
  transition:background .15s,transform .15s;
}
nav button:hover{background:rgba(255,255,255,.14)}
nav button.active{background:rgba(255,255,255,.94);color:var(--ocean);box-shadow:0 6px 16px rgba(0,0,0,.14)}
.side-foot{margin-top:auto;font-size:11.5px;line-height:1.6;opacity:.85;padding:10px 8px;border-top:1px solid rgba(255,255,255,.2)}
.main{flex:1;min-width:0;display:flex;flex-direction:column}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:10px;padding:16px 22px 6px}
.topbar .title{font-size:20px;font-weight:700;color:#0c4a6e}
.topbar .right{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.badge{display:inline-flex;align-items:center;gap:6px;padding:5px 11px;border-radius:999px;font-size:12px;font-weight:700;
  background:rgba(255,255,255,.75);border:1px solid var(--line);color:var(--ocean)}
.badge.ok{background:rgba(13,148,136,.14);color:#0f766e;border-color:rgba(13,148,136,.3)}
.badge.warn{background:rgba(217,119,6,.14);color:#b45309;border-color:rgba(217,119,6,.3)}
.badge.danger{background:rgba(220,38,38,.12);color:#b91c1c;border-color:rgba(220,38,38,.3)}
.content{padding:10px 22px 26px;flex:1}
.foot{padding:14px 22px;text-align:center;color:var(--muted);font-size:12px}
.card{
  background:var(--card);backdrop-filter:blur(12px);border:1px solid rgba(255,255,255,.85);
  border-radius:var(--radius);padding:18px;margin-bottom:16px;
  box-shadow:0 10px 30px rgba(3,105,161,.10),inset 0 1px 0 rgba(255,255,255,.9);
}
.card h3{margin:0 0 12px;font-size:15px;color:#0c4a6e;display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.card h3 .spacer{flex:1}
.grid{display:grid;gap:14px}
.grid.stats{grid-template-columns:repeat(auto-fit,minmax(168px,1fr))}
.stat{
  background:linear-gradient(145deg,rgba(255,255,255,.92),rgba(224,244,255,.78));
  border:1px solid rgba(255,255,255,.9);border-radius:var(--radius);padding:16px;
  box-shadow:0 8px 22px rgba(3,105,161,.10);position:relative;overflow:hidden;
}
.stat::after{content:"";position:absolute;right:-18px;top:-18px;width:74px;height:74px;border-radius:50%;
  background:radial-gradient(circle at 35% 35%,rgba(125,211,252,.55),rgba(14,165,233,.08));}
.stat .k{font-size:12px;color:var(--muted);font-weight:700;text-transform:uppercase;letter-spacing:.5px}
.stat .v{font-size:27px;font-weight:800;color:#075985;margin-top:4px}
.row{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end}
.row .field{flex:1;min-width:140px}
.toolbar{display:flex;gap:10px;flex-wrap:wrap;align-items:flex-end;margin-bottom:12px}
.toolbar .field{min-width:150px;flex:0 1 190px}
table{width:100%;border-collapse:separate;border-spacing:0 6px}
th{font-size:11.5px;text-transform:uppercase;letter-spacing:.4px;color:var(--muted);text-align:left;padding:4px 10px}
td{background:rgba(255,255,255,.66);padding:10px;font-size:13.5px;border-top:1px solid rgba(255,255,255,.9);
  border-bottom:1px solid rgba(2,105,161,.08)}
td:first-child{border-left:1px solid rgba(2,105,161,.08);border-radius:13px 0 0 13px}
td:last-child{border-right:1px solid rgba(2,105,161,.08);border-radius:0 13px 13px 0}
.link{background:none;border:0;padding:0;color:var(--ocean);font-weight:700;cursor:pointer;font-size:13.5px;text-decoration:underline;
  text-decoration-color:rgba(2,132,199,.35);text-underline-offset:3px}
.link:hover{color:var(--sky)}
.actions{display:flex;gap:6px;flex-wrap:wrap}
.empty{padding:20px;text-align:center;color:var(--muted);font-size:13.5px}
pre.log{
  background:rgba(8,51,68,.92);color:#d8f3ff;border-radius:15px;padding:14px;font-size:12px;line-height:1.5;
  overflow:auto;max-height:420px;white-space:pre-wrap;word-break:break-word;
}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px}
.kv .item{background:rgba(255,255,255,.7);border:1px solid var(--line);border-radius:14px;padding:10px 12px}
.kv .item small{display:block;color:var(--muted);font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.4px}
.kv .item b{font-size:13.5px;word-break:break-word}
.copy-row{display:flex;align-items:center;gap:8px;background:rgba(255,255,255,.75);border:1px solid var(--line);
  border-radius:13px;padding:8px 10px;margin:6px 0}
.copy-row .txt{flex:1;min-width:0;font-size:12.5px;font-family:ui-monospace,Consolas,monospace;word-break:break-all}
.modal-root{position:fixed;inset:0;display:none;align-items:center;justify-content:center;padding:20px;z-index:60;
  background:rgba(4,47,74,.35);backdrop-filter:blur(5px)}
.modal-root.open{display:flex}
.modal{
  width:100%;max-width:660px;max-height:88vh;overflow:auto;background:linear-gradient(160deg,#ffffff,#eaf8ff);
  border-radius:24px;padding:22px;border:1px solid rgba(255,255,255,.95);
  box-shadow:0 26px 70px rgba(3,105,161,.35);animation:pop .18s ease-out;
}
@keyframes pop{from{transform:scale(.96);opacity:0}to{transform:scale(1);opacity:1}}
.modal h2{margin:0 0 12px;font-size:18px;color:#0c4a6e;display:flex;align-items:center;gap:8px}
.modal .modal-actions{display:flex;justify-content:flex-end;gap:8px;margin-top:16px;flex-wrap:wrap}
.modal .form-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.toasts{position:fixed;right:18px;top:18px;z-index:80;display:flex;flex-direction:column;gap:8px;max-width:340px}
.toast{
  background:rgba(255,255,255,.95);border:1px solid var(--line);border-left:5px solid var(--wave);
  border-radius:14px;padding:11px 14px;font-size:13px;box-shadow:0 10px 26px rgba(3,105,161,.2);
  animation:slide .2s ease-out;word-break:break-word;
}
.toast.ok{border-left-color:var(--ok)}.toast.err{border-left-color:var(--danger)}
@keyframes slide{from{transform:translateX(24px);opacity:0}to{transform:translateX(0);opacity:1}}
.tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:12px}
.tabs button{border:1px solid var(--line);background:rgba(255,255,255,.65);color:var(--ocean);padding:7px 13px;
  border-radius:999px;font-size:12.5px;font-weight:700;cursor:pointer}
.tabs button.active{background:linear-gradient(135deg,#0ea5e9,#0369a1);color:#fff;border-color:transparent}
.chat{display:grid;grid-template-columns:minmax(220px,300px) 1fr;gap:14px}
@media(max-width:860px){
  .chat{grid-template-columns:1fr}
  .sidebar{position:fixed;left:-270px;z-index:70;transition:left .2s}
  .sidebar.open{left:0}
  #menuToggle{display:inline-flex!important}
}
#menuToggle{display:none;border:0;background:rgba(255,255,255,.8);border-radius:12px;padding:8px 12px;font-size:16px;cursor:pointer;color:var(--ocean);margin-right:8px}
.msg{max-width:82%;padding:9px 12px;border-radius:16px;margin:6px 0;font-size:13px;line-height:1.45;word-break:break-word}
.msg.in{background:rgba(255,255,255,.9);border:1px solid var(--line);border-bottom-left-radius:5px}
.msg.out{background:linear-gradient(135deg,#38bdf8,#0369a1);color:#fff;margin-left:auto;border-bottom-right-radius:5px}
.msg small{display:block;opacity:.7;font-size:10.5px;margin-top:3px}
.msg.fail{opacity:.75;border:1px dashed #b91c1c}
.scroll-list{max-height:440px;overflow:auto;display:flex;flex-direction:column;gap:6px}
.pick{display:flex;justify-content:space-between;gap:8px;align-items:center;background:rgba(255,255,255,.72);
  border:1px solid var(--line);border-radius:14px;padding:9px 11px;cursor:pointer;font-size:13px}
.pick:hover{background:#fff;box-shadow:0 6px 16px rgba(3,105,161,.12)}
.pick.active{border-color:var(--sky);box-shadow:0 0 0 2px rgba(14,165,233,.22)}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:12.5px}
/* --- finitions bleu ocean : reflets, gouttes d'eau, cartes vivantes --- */
body::after{content:"";position:fixed;inset:0;pointer-events:none;z-index:0;opacity:.55;
  background:
    radial-gradient(ellipse 13px 21px at 9% 22%,rgba(255,255,255,.75),rgba(255,255,255,0) 70%),
    radial-gradient(ellipse 9px 15px at 26% 64%,rgba(255,255,255,.6),rgba(255,255,255,0) 70%),
    radial-gradient(ellipse 16px 26px at 48% 14%,rgba(255,255,255,.55),rgba(255,255,255,0) 72%),
    radial-gradient(ellipse 10px 17px at 71% 52%,rgba(255,255,255,.65),rgba(255,255,255,0) 70%),
    radial-gradient(ellipse 14px 22px at 90% 80%,rgba(255,255,255,.55),rgba(255,255,255,0) 72%);
  animation:floaty 13s ease-in-out infinite alternate;}
@keyframes floaty{from{transform:translateY(0) scale(1)}to{transform:translateY(-16px) scale(1.03)}}
.layout,.login-wrap,.toasts,.modal-root{position:relative;z-index:1}
.card{transition:transform .2s ease,box-shadow .2s ease}
.card:hover{box-shadow:0 14px 38px rgba(3,105,161,.15),inset 0 1px 0 rgba(255,255,255,.9)}
.stat{transition:transform .2s ease,box-shadow .2s ease}
.stat:hover{transform:translateY(-2px);box-shadow:0 12px 28px rgba(3,105,161,.16)}
.toast{backdrop-filter:blur(8px)}
.login-card{position:relative;overflow:hidden}
.login-card::after{content:"";position:absolute;right:-40px;bottom:-52px;width:150px;height:150px;border-radius:50%;
  background:radial-gradient(circle at 35% 35%,rgba(125,211,252,.45),rgba(14,165,233,.05) 70%,transparent);pointer-events:none}
.lic-lines{display:flex;flex-direction:column;gap:6px;margin:10px 0}
.lic-line{display:flex;gap:10px;align-items:baseline;background:rgba(255,255,255,.65);border:1px solid var(--line);
  border-radius:12px;padding:8px 11px;font-size:13px}
.lic-line b{min-width:140px;color:var(--muted);font-size:11px;text-transform:uppercase;letter-spacing:.4px}
.lic-line span{word-break:break-word;font-weight:600;flex:1}
.spin{display:inline-block;width:13px;height:13px;border:2px solid rgba(255,255,255,.45);border-top-color:#fff;
  border-radius:50%;animation:spin .8s linear infinite;vertical-align:-2px;margin-right:6px}
@keyframes spin{to{transform:rotate(360deg)}}
@media(max-width:640px){
  .topbar{flex-wrap:wrap;padding:12px 14px 4px}
  .content{padding:8px 14px 22px}
  table{display:block;overflow-x:auto}
  .card{padding:14px;border-radius:16px}
  .lic-line{flex-direction:column;gap:2px}
}
</style></head>
<body>
<div id="loginView" class="login-wrap">
  <form class="login-card" id="loginForm">
    <div class="logo">🜲</div>
    <h1>CONTINENT TUNNEL</h1>
    <p class="sub">🜲 PPS TECH 🜲 — Administration</p>
    <div class="grid">
      <label class="field">Utilisateur<input id="lu" autocomplete="username" required></label>
      <label class="field">Mot de passe<input id="lp" type="password" autocomplete="current-password" required></label>
      <button class="btn" type="submit">Se connecter</button>
    </div>
  </form>
</div>
<div id="licenseView" class="login-wrap hidden">
  <div class="login-card" style="max-width:560px">
    <div class="logo">🜲</div>
    <h1>CONTINENT TUNNEL</h1>
    <p class="sub">🜲 PPS TECH 🜲 — Licence</p>
    <div id="licenseBody"></div>
    <div class="row" style="margin-top:14px">
      <button id="licenseCheck" class="btn" type="button">Verifier maintenant</button>
      <button id="licenseLogout" class="btn ghost" type="button">Se deconnecter</button>
    </div>
  </div>
</div>
<div id="appView" class="layout hidden">
  <aside class="sidebar" id="sidebar">
    <div class="brand"><div class="mark">🜲</div><div><b>CONTINENT TUNNEL</b><small>PPS TECH</small></div></div>
    <nav id="nav"></nav>
    <div class="side-foot">Auto Script By <b>Continent Team</b><br>🜲 PPS TECH 🜲</div>
  </aside>
  <div class="main">
    <header class="topbar">
      <div style="display:flex;align-items:center"><button id="menuToggle" type="button">☰</button><span class="title" id="pageTitle">Tableau de bord</span></div>
      <div class="right"><span id="whoBadge" class="badge"></span></div>
    </header>
    <section id="content" class="content"></section>
    <footer class="foot">🜲 PPS TECH 🜲 — Auto Script By Continent Team</footer>
  </div>
</div>
<div id="modalRoot" class="modal-root"><div class="modal" id="modalBox"></div></div>
<div id="toasts" class="toasts"></div>
<script>
/* ---------- utilitaires ---------- */
const $=id=>document.getElementById(id);
const S={me:null,catalog:null,configs:null,section:'dashboard',accounts:{proto:'',status:'',search:''}};
function h(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined&&text!==null)e.textContent=String(text);return e}
function clear(e){while(e.firstChild)e.removeChild(e.firstChild)}
function toast(msg,kind){
  const t=h('div','toast '+(kind||''),msg);$('toasts').appendChild(t);
  setTimeout(()=>{t.style.opacity='0';t.style.transform='translateX(20px)';t.style.transition='all .25s';setTimeout(()=>t.remove(),260)},4200);
}
async function api(action,data){
  const r=await fetch('api/'+action,{method:'POST',credentials:'same-origin',
    headers:{'Content-Type':'application/json','X-Requested-With':'continentpanel'},
    body:JSON.stringify(data||{})});
  if(r.status===401){showLogin();throw new Error('Non connecte');}
  let j;try{j=await r.json()}catch(e){throw new Error('Reponse invalide')}
  if(j&&j.locked){showLicense(j.license||{valid:false,status:'unverified',message:j.error});throw new Error(j.error||'Licence invalide')}
  if(!j.ok)throw new Error(j.error||'Erreur');
  return j.data;
}
function showLogin(){$('appView').classList.add('hidden');$('licenseView').classList.add('hidden');$('loginView').classList.remove('hidden')}
function showLicense(lic){
  lic=lic||{};
  $('appView').classList.add('hidden');$('loginView').classList.add('hidden');$('licenseView').classList.remove('hidden');
  const box=$('licenseBody');clear(box);
  const map={valid:['Valide','ok'],expired:['Expiree','danger'],ip_denied:['IP non autorisee','danger'],unknown_key:['Cle inconnue','danger'],suspended:['Suspendue','danger'],unverified:['Non verifiee','warn'],invalid_format:['Format invalide','danger'],missing:['Absente','danger']};
  const st=map[lic.status]||[lic.status||'Inconnue','warn'];
  const top=h('div','row');top.style.justifyContent='center';top.appendChild(badge(st[0],st[1]));box.appendChild(top);
  const lines=h('div','lic-lines');
  const add=(k,v)=>{const r=h('div','lic-line');r.appendChild(h('b','',k));r.appendChild(h('span','',v||'-'));lines.appendChild(r)};
  add('Expiration',(lic.expires||'-')+(lic.days_left!==null&&lic.days_left!==undefined?(' ('+lic.days_left+' j)'):''));
  add('Cle',lic.key||'-');add('IP du serveur',lic.ip||'-');add('IP autorisees',(lic.ips||[]).join(', ')||'-');
  add('Source',lic.source||'-');add('Derniere verification',lic.last_check_at||'-');
  if(lic.customer)add('Client',lic.customer);
  box.appendChild(lines);
  if(lic.message)box.appendChild(h('div','empty',lic.message));
  if(lic.expired_since&&lic.status==='expired')box.appendChild(h('div','empty','Expiration constatee en ligne depuis le '+lic.expired_since+'. Une prolongation publiee sur la source centrale reactive automatiquement le service.'));
  box.appendChild(h('div','empty','Les fonctionnalites protegees sont suspendues tant que la licence n\'est pas valide. Les donnees restent intactes.'));
}
$('licenseCheck').onclick=async()=>{
  const b=$('licenseCheck');b.disabled=true;b.textContent='Verification...';
  try{const lic=await api('license_check');
    if(lic.valid){toast('Licence validee','ok');$('licenseView').classList.add('hidden');await startApp();}
    else{showLicense(lic);toast(lic.message||'Licence invalide','err');}
  }catch(e){toast(e.message,'err')}
  finally{b.disabled=false;b.textContent='Verifier maintenant'}
};
$('licenseLogout').onclick=logout;
function closeModal(){$('modalRoot').classList.remove('open');clear($('modalBox'))}
function openModal(title,bodyNode,actions){
  const box=$('modalBox');clear(box);
  const hd=h('h2','',title);box.appendChild(hd);
  box.appendChild(bodyNode);
  const act=h('div','modal-actions');
  if(actions)actions.forEach(b=>act.appendChild(b));
  const cl=h('button','btn ghost','Fermer');cl.type='button';cl.onclick=closeModal;act.appendChild(cl);
  box.appendChild(act);
  $('modalRoot').classList.add('open');
}
$('modalRoot').addEventListener('click',e=>{if(e.target===$('modalRoot'))closeModal()});
document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal()});
function confirmBox(title,text,onOk,label){
  const d=document.createElement('div');d.appendChild(h('p','',text));
  const ok=h('button','btn danger',label||'Confirmer');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{await onOk();closeModal()}catch(e){toast(e.message,'err');ok.disabled=false}};
  openModal(title,d,[ok]);
}
function field(label,input){const l=h('label','field',label);l.appendChild(input);return l}
function copyBtn(text){
  const b=h('button','btn ghost sm','Copier');b.type='button';
  b.onclick=async()=>{try{await navigator.clipboard.writeText(text);toast('Copie','ok')}catch(e){
    const ta=document.createElement('textarea');ta.value=text;document.body.appendChild(ta);ta.select();
    try{document.execCommand('copy');toast('Copie','ok')}catch(_){toast('Copie impossible','err')}ta.remove();}};
  return b;
}
function copyRow(label,value){
  const row=h('div','copy-row');const t=h('div','txt');t.appendChild(h('div','',label));
  const v=h('div','mono',value);t.appendChild(v);row.appendChild(t);row.appendChild(copyBtn(String(value)));return row;
}
function badge(text,kind){return h('span','badge '+(kind||''),text)}
function statusBadge(st){
  const map={active:['Actif','ok'],suspended:['Suspendu','warn'],expired:['Expire','danger']};
  const x=map[st]||[st,''];return badge(x[0],x[1]);
}
function fmtBytes(b){b=Number(b||0);if(b<=0)return '0';const u=['o','Ko','Mo','Go','To'];let i=0;while(b>=1024&&i<u.length-1){b/=1024;i++}return b.toFixed(i?1:0)+' '+u[i]}
function selectEl(options,value){
  const s=document.createElement('select');
  options.forEach(o=>{const op=document.createElement('option');op.value=o.v;op.textContent=o.t;s.appendChild(op)});
  if(value!==undefined&&value!==null)s.value=String(value);return s;
}
/* ---------- login ---------- */
$('loginForm').addEventListener('submit',async e=>{
  e.preventDefault();
  try{
    const r=await fetch('api/login',{method:'POST',credentials:'same-origin',
      headers:{'Content-Type':'application/json','X-Requested-With':'continentpanel'},
      body:JSON.stringify({username:$('lu').value,password:$('lp').value})});
    const j=await r.json();
    if(!j.ok){toast(j.error||'Echec','err');return}
    await startApp();
  }catch(e){toast('Connexion impossible','err')}
});
function logout(){
  api('logout').catch(()=>{}).finally(()=>{location.reload()});
}
/* ---------- navigation ---------- */
const NAV={
  owner:[['dashboard','Tableau de bord'],['accounts','Comptes'],['configs','Configurations'],['ports','Ports & pare-feu'],['users','Utilisateurs & quotas'],['telegram','Messagerie Telegram'],['audit','Journal'],['backups','Sauvegardes'],['services','Services'],['panel','Panel, domaine & certificats'],['license','Licence & systeme'],['profile','Mon profil']],
  admin:[['dashboard','Tableau de bord'],['accounts','Comptes'],['configs','Configurations'],['ports','Ports & pare-feu'],['telegram','Messagerie Telegram'],['audit','Journal'],['profile','Mon profil']],
  reseller:[['dashboard','Tableau de bord'],['accounts','Mes comptes'],['configs','Configurations'],['ports','Ports & pare-feu'],['users','Sous-revendeurs & quota'],['profile','Mon profil']],
  sub_reseller:[['dashboard','Tableau de bord'],['accounts','Mes comptes'],['configs','Configurations'],['ports','Ports & pare-feu'],['profile','Mon profil']],
  client:[['dashboard','Tableau de bord'],['accounts','Mes comptes'],['profile','Mon profil']]
};
async function startApp(){
  try{
    const lic=await api('license_status');
    if(!lic.valid){showLicense(lic);return;}
    S.me=await api('profile');
  }catch(e){
    if(!$('licenseView').classList.contains('hidden'))return;
    showLogin();return;
  }
  $('loginView').classList.add('hidden');$('licenseView').classList.add('hidden');$('appView').classList.remove('hidden');
  $('whoBadge').textContent=S.me.username+' · '+roleLabel(S.me.role);
  S.catalog=await api('catalog');
  buildNav();
  await go('dashboard');
}
function roleLabel(r){return {owner:'Proprietaire',admin:'Administrateur',reseller:'Revendeur',sub_reseller:'Sous-revendeur',client:'Client'}[r]||r}
function buildNav(){
  const nav=$('nav');clear(nav);
  (NAV[S.me.role]||NAV.client).forEach(([id,label])=>{
    const b=h('button','',label);b.type='button';b.dataset.section=id;
    b.onclick=()=>{go(id);$('sidebar').classList.remove('open')};
    nav.appendChild(b);
  });
}
async function go(section){
  S.section=section;
  document.querySelectorAll('#nav button').forEach(b=>b.classList.toggle('active',b.dataset.section===section));
  const nav=(NAV[S.me.role]||NAV.client).find(x=>x[0]===section);
  $('pageTitle').textContent=nav?nav[1]:section;
  const c=$('content');clear(c);
  const loader=h('div','card empty','Chargement...');c.appendChild(loader);
  try{
    const fn={dashboard:renderDashboard,accounts:renderAccounts,configs:renderConfigs,ports:renderPorts,
      users:renderUsers,telegram:renderTelegram,audit:renderAudit,backups:renderBackups,services:renderServices,
      panel:renderPanel,license:renderLicense,profile:renderProfile}[section];
    if(fn)await fn(c);
  }catch(e){clear(c);const d=h('div','card empty','Erreur: '+e.message);c.appendChild(d)}
}
function isOwner(){return S.me.role==='owner'}
function isAdmin(){return S.me.role==='owner'||S.me.role==='admin'}
function canAll(){return isAdmin()}
/* ---------- tableau de bord ---------- */
async function renderDashboard(c){
  const d=await api('dashboard');
  const g=h('div','grid stats');
  const cards=[['Comptes',d.accounts.total],['Actifs',d.accounts.by_status.active||0],['Suspendus',d.accounts.by_status.suspended||0],['Expires',d.accounts.by_status.expired||0],['Configurations',d.configs]];
  if(d.users!==undefined)cards.push(['Utilisateurs',d.users]);
  if(d.tg_users!==undefined)cards.push(['Utilisateurs Telegram',d.tg_users]);
  if(d.pending_requests)cards.push(['Demandes d\'acces',d.pending_requests]);
  cards.forEach(([k,v])=>{const s=h('div','stat');s.appendChild(h('div','k',k));s.appendChild(h('div','v',v));g.appendChild(s)});
  c.appendChild(g);
  if(d.quota){
    const q=d.quota,card=h('div','card');
    card.appendChild(h('h3','','Mon quota'));
    const kv=h('div','kv');
    const add=(k,v)=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',v));kv.appendChild(i)};
    add('Quota recu',q.unlimited?'Illimite':(q.received_days+' jours'));
    add('Quota distribue',q.allocated_days+' jours');
    add('Quota restant',q.unlimited?'Illimite':(q.remaining_days+' jours'));
    add('Comptes actifs',q.accounts_active+(q.unlimited?'':' / '+q.accounts_limit));
    add('Duree max par compte',q.max_days?q.max_days+' jours':'Illimitee');
    add('Expiration',q.expires_at||'Illimitee');
    card.appendChild(kv);c.appendChild(card);
  }
  if(d.accounts.by_proto&&Object.keys(d.accounts.by_proto).length){
    const card=h('div','card');card.appendChild(h('h3','','Comptes par protocole'));
    const t=document.createElement('table');t.innerHTML='<thead><tr><th>Protocole</th><th>Total</th><th>Actifs</th><th>Suspendus</th><th>Expires</th></tr></thead>';
    const tb=document.createElement('tbody');
    Object.keys(d.accounts.by_proto).sort().forEach(p=>{
      const x=d.accounts.by_proto[p],tr=document.createElement('tr');
      [p.toUpperCase(),x.total,x.active||0,x.suspended||0,x.expired||0].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});
      tb.appendChild(tr);
    });
    t.appendChild(tb);card.appendChild(t);c.appendChild(card);
  }
}
/* ---------- comptes ---------- */
function protoOptions(configs){
  const out=[];
  ['ssh','zivpn','udp','vless','vmess','trojan','shadowsocks','socks','http','wireguard','hysteria','masque'].forEach(p=>out.push({v:p,t:p.toUpperCase()}));
  return out;
}
async function loadConfigs(){
  if(!S.configs)S.configs=await api('configs_list');
  return S.configs;
}
async function renderAccounts(c){
  const cfgs=(S.catalog.xray_protocols.includes(S.accounts.proto)?await loadConfigs():(S.configs||[]));
  const card=h('div','card');
  const head=h('h3');head.appendChild(document.createTextNode('Comptes'));
  const spacer=h('span','spacer');head.appendChild(spacer);
  const addBtn=h('button','btn','+ Creer un compte');addBtn.type='button';
  card.appendChild(head);
  const tb=h('div','toolbar');
  const ps=selectEl([{v:'',t:'Tous les protocoles'},...protoOptions()],S.accounts.proto);
  ps.onchange=()=>{S.accounts.proto=ps.value;go('accounts')};
  const ss=selectEl([{v:'',t:'Tous les statuts'},{v:'active',t:'Actifs'},{v:'suspended',t:'Suspendus'},{v:'expired',t:'Expires'}],S.accounts.status);
  ss.onchange=()=>{S.accounts.status=ss.value;go('accounts')};
  const si=document.createElement('input');si.placeholder='Rechercher un nom...';si.value=S.accounts.search;
  let timer=null;si.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{S.accounts.search=si.value;go('accounts')},350)};
  tb.appendChild(field('Protocole',ps));tb.appendChild(field('Statut',ss));tb.appendChild(field('Recherche',si));
  if(canAll())tb.appendChild(addBtn);
  card.appendChild(tb);
  addBtn.onclick=()=>openAccountCreate();
  const data=await api('accounts_list',{proto:S.accounts.proto||null,status:S.accounts.status||null,search:S.accounts.search||null});
  if(!data.length){card.appendChild(h('div','empty','Aucun compte trouve.'))}
  else{
    const t=document.createElement('table');
    const thead=document.createElement('thead');const hr=document.createElement('tr');
    ['Nom','Protocole','Configuration','Expiration','Restant','Statut','Trafic','Actions'].forEach(x=>{const th=document.createElement('th');th.textContent=x;hr.appendChild(th)});
    thead.appendChild(hr);t.appendChild(thead);
    const body=document.createElement('tbody');
    data.forEach(a=>{
      const tr=document.createElement('tr');
      const tdName=document.createElement('td');
      const nm=h('button','link',a.username);nm.type='button';nm.onclick=()=>openAccountDetail(a.proto,a.username,a.config_id);
      tdName.appendChild(nm);tr.appendChild(tdName);
      [a.proto.toUpperCase(),a.config_name||'-',a.expiry,(a.remaining_days||0)+' j'].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});
      const tdSt=document.createElement('td');tdSt.appendChild(statusBadge(a.status));tr.appendChild(tdSt);
      const tdTr=document.createElement('td');tdTr.textContent=fmtBytes(a.used_bytes)+(a.quota_bytes?' / '+fmtBytes(a.quota_bytes):'');
      tr.appendChild(tdTr);
      const tdA=document.createElement('td');const acts=h('div','actions');
      const bd=h('button','btn ghost sm','Details');bd.type='button';bd.onclick=()=>openAccountDetail(a.proto,a.username,a.config_id);acts.appendChild(bd);
      if(S.catalog.system_protocols.includes(a.proto)){
        const br=h('button','btn ghost sm','Renouveler');br.type='button';br.onclick=()=>openRenew(a);acts.appendChild(br);
        if(a.status==='suspended'){const bu=h('button','btn teal sm','Reactiver');bu.type='button';bu.onclick=()=>actAccount('account_resume',a,'Compte reactive');acts.appendChild(bu)}
        else{const bs=h('button','btn amber sm','Suspendre');bs.type='button';bs.onclick=()=>actAccount('account_suspend',a,'Compte suspendu');acts.appendChild(bs)}
        const bp=h('button','btn ghost sm','Mot de passe');bp.type='button';bp.onclick=()=>openPassword(a);acts.appendChild(bp);
      }else{
        const br=h('button','btn ghost sm','Renouveler');br.type='button';br.onclick=()=>openRenew(a);acts.appendChild(br);
        if(a.status==='suspended'){const bu=h('button','btn teal sm','Reactiver');bu.type='button';bu.onclick=()=>actAccount('account_resume',a,'Compte reactive');acts.appendChild(bu)}
        else{const bs=h('button','btn amber sm','Suspendre');bs.type='button';bs.onclick=()=>actAccount('account_suspend',a,'Compte suspendu');acts.appendChild(bs)}
      }
      const bq=h('button','btn ghost sm','Quota');bq.type='button';bq.onclick=()=>openQuota(a);acts.appendChild(bq);
      const bdel=h('button','btn danger sm','Supprimer');bdel.type='button';
      bdel.onclick=()=>confirmBox('Supprimer le compte','Supprimer definitivement '+a.username+' ('+a.proto.toUpperCase()+') du moteur ?',async()=>{
        await api('account_delete',{proto:a.proto,username:a.username,config_id:a.config_id});
        toast('Compte supprime','ok');go('accounts');
      },'Supprimer');
      acts.appendChild(bdel);
      tdA.appendChild(acts);tr.appendChild(tdA);
      body.appendChild(tr);
    });
    t.appendChild(body);card.appendChild(t);
  }
  c.appendChild(card);
}
async function actAccount(action,a,msg){
  try{
    const r=await api(action,{proto:a.proto,username:a.username,config_id:a.config_id});
    toast(typeof r==='string'?r:msg,'ok');go('accounts');
  }catch(e){toast(e.message,'err')}
}
function configSelectFor(proto,value){
  const cfgs=(S.configs||[]).filter(x=>x.protocol===proto);
  if(!cfgs.length)return null;
  return selectEl(cfgs.map(x=>({v:x.id,t:x.name+' ('+x.transport+'/'+x.security+(x.enabled?'':', desactivee')+')'})),value);
}
function openAccountCreate(presetProto){
  const wrap=document.createElement('div');
  const grid=h('div','form-grid');
  const proto=selectEl(protoOptions(),presetProto||S.accounts.proto||'ssh');
  const user=document.createElement('input');user.placeholder='nom_client';
  const pass=document.createElement('input');pass.placeholder='Mot de passe (min 4)';pass.type='text';
  const days=document.createElement('input');days.type='number';days.min='1';days.value='30';
  const qmb=document.createElement('input');qmb.type='number';qmb.min='0';qmb.value='0';qmb.placeholder='0 = illimite';
  const note=document.createElement('input');note.placeholder='Note interne (optionnel)';
  grid.appendChild(field('Protocole',proto));
  const cfgWrap=h('div');grid.appendChild(cfgWrap);
  const passWrap=field('Mot de passe',pass);grid.appendChild(passWrap);
  grid.appendChild(field('Duree (jours)',days));
  grid.appendChild(field('Quota trafic (Mo, 0=illimite)',qmb));
  grid.appendChild(field('Note',note));
  wrap.appendChild(grid);
  const hint=h('div','empty','');wrap.appendChild(hint);
  function refresh(){
    clear(cfgWrap);
    const p=proto.value;
    passWrap.style.display=(p==='ssh'||p==='zivpn'||p==='udp')?'':'none';
    if(S.catalog.xray_protocols.includes(p)){
      const sel=configSelectFor(p);
      if(sel){cfgWrap.appendChild(field('Configuration',sel));}
      else{cfgWrap.appendChild(h('div','badge warn','Aucune configuration '+p.toUpperCase()+' active'))}
      hint.textContent='Un identifiant (UUID/mot de passe) sera genere. La fiche de connexion s\'affichera apres creation.';
    }else if(p==='udp'){hint.textContent='UDP Custom utilise les identifiants SSH (ports 36712).'}
    else if(p==='zivpn'){hint.textContent='Compte ZIVPN (UDP 5667).'}
    else{hint.textContent='Compte SSH/Dropbear/WS (OpenSSH 22, Dropbear 109/143, WS 80/443).'}
  }
  proto.onchange=refresh;refresh();
  const ok=h('button','btn','Creer le compte');ok.type='button';
  ok.onclick=async()=>{
    ok.disabled=true;
    try{
      const p=proto.value;
      const sel=cfgWrap.querySelector('select');
      const data={proto:p,username:user.value.trim(),days:days.value,quota_mb:qmb.value,note:note.value};
      if(passWrap.style.display!=='none')data.password=pass.value;
      if(sel)data.config_id=sel.value||null;
      const r=await api('account_create',data);
      toast('Client cree','ok');
      closeModal();
      if(r&&r.config_id!==undefined&&S.catalog.xray_protocols.includes(p)){openAccountDetail(p,r.username,r.config_id,true,r)}
      else{openAccountDetail(p,r.username,null,true,r)}
      if(S.section==='accounts')go('accounts');
    }catch(e){toast(e.message,'err');ok.disabled=false}
  };
  openModal('Creer un compte client',wrap,[ok]);
}
function detailNode(d,created){
  const box=document.createElement('div');
  const top=h('div','row');top.appendChild(badge(d.proto.toUpperCase()));top.appendChild(statusBadge(d.status));
  if(d.config_name)top.appendChild(badge('Config: '+d.config_name));
  box.appendChild(top);
  const kv=h('div','kv');
  const add=(k,v)=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',v));kv.appendChild(i)};
  add('Nom',d.username);
  add('Expiration',d.expiry+' ('+d.remaining_days+' j restants)');
  add('Cree le',d.created_at||'-');
  add('Createur',d.created_by||'-');
  add('Trafic',fmtBytes(d.used_bytes)+(d.quota_bytes?' / '+fmtBytes(d.quota_bytes):' / illimite'));
  add('Connexion',d.connection||'-');
  box.appendChild(kv);
  if(d.links&&Object.keys(d.links).length){
    box.appendChild(h('h3','','Informations de connexion'));
    const labels={link:'Lien',config:'Configuration WireGuard',address:'Adresse',private_key:'Cle privee',public_key:'Cle publique',preshared_key:'Cle pre-partagee',allowed_ips:'AllowedIPs',endpoint:'Endpoint',host:'Hote',port:'Port',path:'PATH',sni:'SNI',username:'Utilisateur',password:'Mot de passe',method:'Methode',serviceName:'ServiceName'};
    Object.keys(d.links).forEach(k=>{
      let v=d.links[k];if(v===null||v===undefined||v==='')return;
      if(typeof v==='object')v=JSON.stringify(v);
      if(k==='config'){const pre=h('pre','log',String(v));box.appendChild(h('small','','Configuration WireGuard'));box.appendChild(pre);box.appendChild(copyBtn(String(v)));return}
      box.appendChild(copyRow(labels[k]||k,String(v)));
    });
  }
  if(created&&created.password){
    box.appendChild(h('h3','','Identifiants (affiches une seule fois)'));
    box.appendChild(copyRow('Utilisateur',created.username));
    box.appendChild(copyRow('Mot de passe',created.password));
  }
  if(d.note_secret)box.appendChild(h('div','empty',d.note_secret));
  if(d.note)box.appendChild(h('div','empty','Note: '+d.note));
  return box;
}
async function openAccountDetail(proto,username,configId,isNew,created){
  try{
    const d=await api('account_detail',{proto:proto,username:username,config_id:configId||null});
    openModal(d.username+' — '+d.proto.toUpperCase(),detailNode(d,isNew?created:null));
  }catch(e){toast(e.message,'err')}
}
function openRenew(a){
  const wrap=document.createElement('div');const inp=document.createElement('input');inp.type='number';inp.min='1';inp.value='30';
  wrap.appendChild(field('Jours a ajouter pour '+a.username,inp));
  const ok=h('button','btn','Renouveler');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{const r=await api('account_renew',{proto:a.proto,username:a.username,days:inp.value,config_id:a.config_id});toast(typeof r==='string'?r:'Renouvele','ok');closeModal();go('accounts')}catch(e){toast(e.message,'err');ok.disabled=false}};
  openModal('Renouveler '+a.username,wrap,[ok]);
}
function openQuota(a){
  const wrap=document.createElement('div');const inp=document.createElement('input');inp.type='number';inp.min='0';
  inp.value=a.quota_bytes?Math.round(a.quota_bytes/1048576):0;
  wrap.appendChild(field('Quota trafic en Mo (0 = illimite)',inp));
  const ok=h('button','btn','Enregistrer');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{await api('account_quota',{proto:a.proto,username:a.username,quota_mb:inp.value,config_id:a.config_id});toast('Quota mis a jour','ok');closeModal();go('accounts')}catch(e){toast(e.message,'err');ok.disabled=false}};
  openModal('Quota trafic — '+a.username,wrap,[ok]);
}
function openPassword(a){
  const wrap=document.createElement('div');const inp=document.createElement('input');inp.type='text';inp.placeholder='Nouveau mot de passe';
  wrap.appendChild(field('Nouveau mot de passe pour '+a.username,inp));
  const ok=h('button','btn','Modifier');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{await api('account_password',{proto:a.proto,username:a.username,password:inp.value,config_id:a.config_id});toast('Mot de passe modifie','ok');closeModal()}catch(e){toast(e.message,'err');ok.disabled=false}};
  openModal('Mot de passe — '+a.username,wrap,[ok]);
}
/* ---------- configurations ---------- */
const TRANSPORTS=['raw','websocket','httpupgrade','xhttp','grpc','mkcp','hysteria','masque','xdrive','none'];
const SECS=['none','tls','reality'];
async function renderConfigs(c){
  S.configs=await api('configs_list');
  const card=h('div','card');
  const head=h('h3','','Configurations Xray');
  if(isOwner()){const b=h('button','btn','+ Nouvelle configuration');b.type='button';b.onclick=()=>openConfigForm(null);head.appendChild(h('span','spacer'));head.appendChild(b)}
  card.appendChild(head);
  if(!S.configs.length){card.appendChild(h('div','empty','Aucune configuration.'))}
  else{
    const t=document.createElement('table');t.innerHTML='<thead><tr><th>Nom</th><th>Protocole</th><th>Transport</th><th>Securite</th><th>Port local</th><th>Exposition</th><th>PATH</th><th>Comptes</th><th>Etat</th><th>Actions</th></tr></thead>';
    const body=document.createElement('tbody');
    S.configs.forEach(cf=>{
      const tr=document.createElement('tr');
      [cf.name,cf.protocol.toUpperCase(),cf.transport,cf.security,cf.listen+':'+cf.port,
       cf.expose==='nginx'?('nginx :'+cf.public_port+' (TLS)'):'directe',cf.path||'(vide)',cf.clients].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});
      const st=document.createElement('td');st.appendChild(badge(cf.enabled?'Active':'Desactivee',cf.enabled?'ok':'warn'));tr.appendChild(st);
      const tdA=document.createElement('td');const acts=h('div','actions');
      const bp=h('button','btn ghost sm','PATH');bp.type='button';bp.onclick=()=>openPathForm(cf);acts.appendChild(bp);
      if(isOwner()){
        const be=h('button','btn ghost sm','Modifier');be.type='button';be.onclick=()=>openConfigForm(cf);acts.appendChild(be);
        const bt=h('button','btn '+(cf.enabled?'amber':'teal')+' sm',cf.enabled?'Desactiver':'Activer');bt.type='button';
        bt.onclick=async()=>{try{const r=await api('config_toggle',{id:cf.id,enabled:!cf.enabled});toast(r,'ok');S.configs=null;go('configs')}catch(e){toast(e.message,'err')}};acts.appendChild(bt);
        const bd=h('button','btn danger sm','Supprimer');bd.type='button';
        bd.onclick=()=>confirmBox('Supprimer la configuration','Supprimer '+cf.name+' ? Les comptes associes seront aussi supprimes du moteur.',async()=>{
          try{const r=await api('config_delete',{id:cf.id,force:true});toast(r,'ok');S.configs=null;go('configs')}catch(e){toast(e.message,'err')}
        },'Supprimer');acts.appendChild(bd);
      }
      tdA.appendChild(acts);tr.appendChild(tdA);body.appendChild(tr);
    });
    t.appendChild(body);card.appendChild(t);
  }
  const info=h('div','empty','Les comptes restent attaches a leur configuration. Modifier un PATH ne supprime aucun compte : les clients doivent utiliser le nouveau PATH. Le partage nginx exige un PATH unique sur 443/80.');
  card.appendChild(info);c.appendChild(card);
}
function openPathForm(cf){
  const wrap=document.createElement('div');
  const inp=document.createElement('input');inp.value=cf.path||'';inp.placeholder='ex: /vless';
  wrap.appendChild(field('PATH de '+cf.name,inp));
  wrap.appendChild(h('div','empty','Valeur appliquee actuellement: '+(cf.path||'(vide)')+'. PATH vide ou "/" accepte seulement hors partage nginx.'));
  const ok=h('button','btn','Appliquer');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{const r=await api('config_path',{id:cf.id,path:inp.value.trim()});toast(r,'ok');closeModal();S.configs=null;go('configs')}catch(e){toast(e.message,'err');ok.disabled=false}};
  openModal('Changer le PATH — '+cf.name,wrap,[ok]);
}
function openConfigForm(cf){
  const editing=!!cf;const wrap=document.createElement('div');
  const grid=h('div','form-grid');
  const name=document.createElement('input');name.value=cf?cf.name:'';
  const proto=selectEl(S.catalog.xray_protocols.map(p=>({v:p,t:p.toUpperCase()})),cf?cf.protocol:'vless');
  const trans=selectEl(TRANSPORTS.map(t=>({v:t,t})),cf?cf.transport:'websocket');
  const sec=selectEl(SECS.map(s=>({v:s,t:s})),cf?cf.security:'tls');
  const listen=document.createElement('input');listen.value=cf?cf.listen:'127.0.0.1';
  const port=document.createElement('input');port.type='number';port.value=cf?cf.port:443;
  const expose=selectEl([{v:'nginx',t:'Partage nginx (443/80 par PATH)'},{v:'direct',t:'Directe (port Xray)'}],cf?cf.expose:'nginx');
  const pubport=selectEl([{v:'443',t:'443 (HTTPS)'},{v:'80',t:'80 (HTTP)'}],cf?String(cf.public_port||443):'443');
  const path=document.createElement('input');path.value=cf?cf.path:'';
  const host=document.createElement('input');host.value=cf?cf.host:'';
  const sni=document.createElement('input');sni.value=cf?cf.sni:'';
  const domain=document.createElement('input');domain.value=cf?cf.domain:'';
  const flow=selectEl([{v:'',t:'Aucun'},{v:'xtls-rprx-vision',t:'xtls-rprx-vision (VLESS RAW TLS/REALITY)'}],cf?cf.flow:'');
  const cert=document.createElement('input');cert.value=cf?cf.cert:'';cert.placeholder='/etc/xray/xray.crt';
  const key=document.createElement('input');key.value=cf?cf.key:'';key.placeholder='/etc/xray/xray.key';
  grid.appendChild(field('Nom',name));grid.appendChild(field('Protocole',proto));grid.appendChild(field('Transport',trans));
  grid.appendChild(field('Securite',sec));grid.appendChild(field('Adresse d\'ecoute',listen));grid.appendChild(field('Port Xray local',port));
  grid.appendChild(field('Exposition',expose));grid.appendChild(field('Port public nginx',pubport));grid.appendChild(field('PATH / serviceName',path));
  grid.appendChild(field('Host (HTTP)',host));grid.appendChild(field('SNI',sni));grid.appendChild(field('Domaine',domain));
  grid.appendChild(field('Flow',flow));grid.appendChild(field('Certificat TLS',cert));grid.appendChild(field('Cle TLS',key));
  const extraBox=h('div','form-grid');
  const exVal=cf&&cf.extra?cf.extra:{};
  const mkEx=(k,ph)=>document.createElement('input');
  const rTarget=mkEx();rTarget.placeholder='www.microsoft.com:443';rTarget.value=exVal.target||'';
  const rNames=mkEx();rNames.placeholder='www.microsoft.com, example.com';rNames.value=(exVal.server_names||[]).join(', ');
  const rPriv=mkEx();rPriv.placeholder='genere automatiquement';rPriv.value=exVal.private_key||'';
  const rSid=mkEx();rSid.placeholder='0123abcd (auto)';rSid.value=(exVal.short_ids||[]).join(', ');
  const sMethod=mkEx();sMethod.placeholder='aes-128-gcm';sMethod.value=exVal.method||'aes-128-gcm';
  const xMode=mkEx();xMode.placeholder='auto';xMode.value=exVal.xhttp_mode||'auto';
  const kSeed=mkEx();kSeed.placeholder='seed mKCP';kSeed.value=exVal.seed||'';
  const tAddr=mkEx();tAddr.placeholder='127.0.0.1';tAddr.value=exVal.address||'';
  const tPort=mkEx();tPort.type='number';tPort.placeholder='port cible';tPort.value=exVal.rewrite_port||'';
  const mAddr=mkEx();mAddr.placeholder='10.10.10.1/24';mAddr.value=Array.isArray(exVal.address)?exVal.address.join(', '):(exVal.address||'10.10.10.1/24');
  [['REALITY target',rTarget],['REALITY serverNames (virgules)',rNames],['REALITY privateKey (auto)',rPriv],['REALITY shortIds (virgules)',rSid],
   ['Shadowsocks methode',sMethod],['XHTTP mode',xMode],['mKCP seed',kSeed],['Tunnel adresse cible',tAddr],['Tunnel port cible',tPort],['MASQUE adresse',mAddr]]
   .forEach(([l,i])=>extraBox.appendChild(field(l,i)));
  wrap.appendChild(grid);wrap.appendChild(h('h3','','Options specifiques'));wrap.appendChild(extraBox);
  const statusLine=h('div','empty','');wrap.appendChild(statusLine);
  function refresh(){
    const p=proto.value,t=trans.value,s=sec.value;
    let msg='';
    if(p==='wireguard'){trans.value='none';sec.value='none';msg='WireGuard : transport none, securite none (chiffrement natif).'}
    if(p==='hysteria'){trans.value='hysteria';sec.value='tls';msg='Hysteria 2 (Xray natif) : transport hysteria + TLS.'}
    if(p==='masque'){trans.value='masque';sec.value='tls';msg='MASQUE : transport masque + TLS obligatoire.'}
    const m=S.catalog.matrix[p]||{};
    if(m&&!m[t]&&!['wireguard','hysteria','masque'].includes(p))msg='Attention: transport '+t+' non compatible avec '+p+' selon la doc Xray.';
    else if(m&&m[t]&&!m[t].includes(s)&&!['wireguard','hysteria','masque'].includes(p))msg='Attention: securite '+s+' non compatible avec '+p+' + '+t+'.';
    statusLine.textContent=msg;
  }
  [proto,trans,sec].forEach(e=>e.addEventListener('change',refresh));refresh();
  const ok=h('button','btn',editing?'Enregistrer':'Creer');ok.type='button';
  ok.onclick=async()=>{
    ok.disabled=true;
    try{
      const extra={};
      if(rTarget.value.trim())extra.target=rTarget.value.trim();
      if(rNames.value.trim())extra.server_names=rNames.value.split(',').map(x=>x.trim()).filter(Boolean);
      if(rPriv.value.trim())extra.private_key=rPriv.value.trim();
      if(rSid.value.trim())extra.short_ids=rSid.value.split(',').map(x=>x.trim()).filter(Boolean);
      if(sMethod.value.trim())extra.method=sMethod.value.trim();
      if(xMode.value.trim())extra.xhttp_mode=xMode.value.trim();
      if(kSeed.value.trim())extra.seed=kSeed.value.trim();
      if(tAddr.value.trim())extra.address=tAddr.value.trim();
      if(tPort.value)extra.rewrite_port=tPort.value;
      if(proto.value==='masque'&&mAddr.value.trim())extra.address=mAddr.value.split(',').map(x=>x.trim()).filter(Boolean);
      const data={name:name.value.trim(),protocol:proto.value,transport:trans.value,security:sec.value,listen:listen.value.trim(),port:port.value,
        expose:expose.value,public_port:pubport.value,path:path.value.trim(),host:host.value.trim(),sni:sni.value.trim(),domain:domain.value.trim(),
        flow:flow.value,cert:cert.value.trim(),key:key.value.trim(),extra};
      if(editing)data.id=cf.id;
      const r=await api('config_save',data);
      toast(editing?r:r.message,'ok');closeModal();S.configs=null;go('configs');
    }catch(e){toast(e.message,'err');ok.disabled=false}
  };
  openModal(editing?'Modifier '+cf.name:'Nouvelle configuration',wrap,[ok]);
}
/* ---------- ports ---------- */
async function renderPorts(c){
  const d=await api('ports_list');
  const card=h('div','card');
  const head=h('h3','','Ports configures, ecoute et pare-feu');
  if(isOwner()){const b=h('button','btn','Configurer Dropbear');b.type='button';b.onclick=()=>openDropbear(d.dropbear_ports);head.appendChild(h('span','spacer'));head.appendChild(b)}
  card.appendChild(head);
  const t=document.createElement('table');t.innerHTML='<thead><tr><th>Service</th><th>Port</th><th>Protocole</th><th>Ecoute</th><th>Configure</th><th>En ecoute</th><th>Pare-feu</th></tr></thead>';
  const body=document.createElement('tbody');
  d.ports.forEach(p=>{
    const tr=document.createElement('tr');
    [p.service,p.port,p.proto,p.listen,p.configured?'Oui':'Non',p.listening?'Oui':'Non',p.firewall?'Ouvrir':'Local seulement'].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});
    body.appendChild(tr);
  });
  t.appendChild(body);card.appendChild(t);
  if(!d.listening_check)card.appendChild(h('div','empty','Verification des sockets reels indisponible sur cet environnement (Windows). Sur le VPS, la colonne "En ecoute" reflete ss -lntu.'));
  c.appendChild(card);
  const cc=h('div','card');cc.appendChild(h('h3','','Verifier un conflit de port'));
  const row=h('div','row');
  const pt=document.createElement('input');pt.type='number';pt.placeholder='Port';
  const pr=selectEl([{v:'tcp',t:'TCP'},{v:'udp',t:'UDP'}],'tcp');
  const ls=document.createElement('input');ls.value='0.0.0.0';ls.placeholder='Adresse';
  const btn=h('button','btn','Verifier');btn.type='button';const out=h('div','empty','');
  btn.onclick=async()=>{try{const r=await api('port_check',{port:pt.value,proto:pr.value,listen:ls.value});
    if(r.free){out.textContent='Port libre ('+pt.value+'/'+pr.value+' sur '+ls.value+').'}
    else{out.textContent='Conflit: '+r.conflicts.map(x=>x.service+' ('+x.port+'/'+x.proto+', '+x.listen+')').join(', ');}
  }catch(e){out.textContent=e.message}};
  row.appendChild(field('Port',pt));row.appendChild(field('Protocole',pr));row.appendChild(field('Adresse',ls));row.appendChild(btn);
  cc.appendChild(row);cc.appendChild(out);c.appendChild(cc);
  const fw=h('div','card');fw.appendChild(h('h3','','Regles de pare-feu calculees'));
  const pre=h('pre','log',d.firewall.map(r=>r.command).join('\n')||'Aucune regle externe necessaire.');fw.appendChild(pre);c.appendChild(fw);
}
function openDropbear(ports){
  const wrap=document.createElement('div');const inp=document.createElement('input');inp.value=(ports||[109,143]).join(',');
  wrap.appendChild(field('Ports Dropbear (separes par des virgules)',inp));
  wrap.appendChild(h('div','empty','Le port 22 reste reserve a OpenSSH. Un port deja utilise est refuse avec la liste des services en conflit.'));
  const ok=h('button','btn','Appliquer');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{const r=await api('dropbear_set',{ports:inp.value});toast(r,'ok');closeModal();go('ports')}catch(e){toast(e.message,'err');ok.disabled=false}};
  openModal('Ports Dropbear',wrap,[ok]);
}
/* ---------- utilisateurs / quotas ---------- */
async function renderUsers(c){
  const card=h('div','card');
  const head=h('h3','',isOwner()?'Utilisateurs, roles et quotas':'Sous-revendeurs et quota');
  const addBtn=h('button','btn',isOwner()?'+ Ajouter un utilisateur':'+ Ajouter un sous-revendeur');addBtn.type='button';
  head.appendChild(h('span','spacer'));head.appendChild(addBtn);card.appendChild(head);
  addBtn.onclick=()=>openUserForm();
  if(isOwner()){
    const users=await api('users_list');
    const t=document.createElement('table');t.innerHTML='<thead><tr><th>Nom</th><th>Role</th><th>Parent</th><th>Jours max</th><th>Quota jours (recu / distribue / restant)</th><th>Comptes (actifs / limite)</th><th>Expiration</th><th>Statut</th><th>Actions</th></tr></thead>';
    const body=document.createElement('tbody');
    users.forEach(u=>{
      const q=u.quota||{};const tr=document.createElement('tr');
      const td0=document.createElement('td');const nm=h('button','link',u.username);nm.type='button';nm.onclick=()=>openUserForm(u);td0.appendChild(nm);tr.appendChild(td0);
      const cells=[roleLabel(u.role),u.parent||'-',u.max_days,
        q.unlimited?'Illimite':(q.received_days+' / '+q.allocated_days+' / '+q.remaining_days),
        q.accounts_active+(q.unlimited?' / illimite':' / '+q.accounts_limit),
        u.expires_at||'Jamais'];
      cells.forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});
      const st=document.createElement('td');st.appendChild(badge(u.status==='active'?'Actif':'Desactive',u.status==='active'?'ok':'warn'));tr.appendChild(st);
      const tdA=document.createElement('td');const acts=h('div','actions');
      const be=h('button','btn ghost sm','Modifier');be.type='button';be.onclick=()=>openUserForm(u);acts.appendChild(be);
      if(u.username!==S.me.username){
        const bd=h('button','btn danger sm','Supprimer');bd.type='button';
        bd.onclick=()=>confirmBox('Supprimer utilisateur','Supprimer '+u.username+' ?',async()=>{const r=await api('user_delete',{username:u.username});toast(r,'ok');go('users')},'Supprimer');
        acts.appendChild(bd);
      }
      tdA.appendChild(acts);tr.appendChild(tdA);body.appendChild(tr);
    });
    t.appendChild(body);card.appendChild(t);
  }
  const prof=await api('profile');const q=prof.quota||{};
  const qc=h('div','card');qc.appendChild(h('h3','','Mon quota de revendeur'));
  const kv=h('div','kv');
  const add=(k,v)=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',v));kv.appendChild(i)};
  add('Quota recu',q.unlimited?'Illimite':q.received_days+' jours');
  add('Quota distribue',q.allocated_days+' jours');
  add('Quota consomme',q.consumed_days+' jours');
  add('Quota restant',q.unlimited?'Illimite':q.remaining_days+' jours');
  add('Comptes actifs',q.accounts_active+(q.unlimited?'':' / '+q.accounts_limit));
  add('Duree max / compte',(q.max_days||'illimitee')+' j');
  qc.appendChild(kv);c.appendChild(qc);
  c.appendChild(card);
}
function openUserForm(u){
  const editing=!!u;const wrap=document.createElement('div');const grid=h('div','form-grid');
  const uname=document.createElement('input');uname.value=u?u.username:'';uname.disabled=editing;
  const pw=document.createElement('input');pw.type='text';pw.placeholder=editing?'(inchange)':'Mot de passe';
  const role=selectEl([{v:'reseller',t:'Revendeur'},{v:'sub_reseller',t:'Sous-revendeur'},{v:'admin',t:'Administrateur'},{v:'owner',t:'Proprietaire'},{v:'client',t:'Client'}],u?u.role:'reseller');
  const maxd=document.createElement('input');maxd.type='number';maxd.min='0';maxd.value=u?u.max_days:30;
  const qd=document.createElement('input');qd.type='number';qd.min='0';qd.value=u&&u.quota?u.quota.received_days||0:100;
  const qa=document.createElement('input');qa.type='number';qa.min='0';qa.value=u&&u.quota?u.quota.accounts_limit||0:10;
  const exp=document.createElement('input');exp.type='date';exp.value=u&&u.expires_at?u.expires_at:'';
  const st=selectEl([{v:'active',t:'Actif'},{v:'disabled',t:'Desactive'}],u?u.status:'active');
  grid.appendChild(field('Nom',uname));grid.appendChild(field(editing?'Nouveau mot de passe':'Mot de passe',pw));grid.appendChild(field('Role',role));
  grid.appendChild(field('Duree max par compte (jours)',maxd));grid.appendChild(field('Quota jours',qd));grid.appendChild(field('Quota comptes',qa));
  grid.appendChild(field('Expiration',exp));grid.appendChild(field('Statut',st));
  wrap.appendChild(grid);
  if(!isOwner()){role.disabled=true;[maxd,qa].forEach(x=>x.disabled=true)}
  const ok=h('button','btn',editing?'Enregistrer':'Creer');ok.type='button';
  ok.onclick=async()=>{
    ok.disabled=true;
    try{
      if(editing){
        const data={username:u.username};if(pw.value)data.password=pw.value;
        if(!role.disabled&&role.value!==u.role)data.role=role.value;
        data.max_days=maxd.value;data.quota_days=qd.value;data.quota_accounts=qa.value;data.expires_at=exp.value||null;data.status=st.value;
        const r=await api('user_update',data);toast(r,'ok');
      }else{
        const data={username:uname.value.trim(),password:pw.value,role:role.value,max_days:maxd.value,quota_days:qd.value,quota_accounts:qa.value,expires_at:exp.value||null};
        let r;
        if(isOwner())r=await api('user_create',data);
        else{r=await api('subreseller_create',data);}
        toast(r,'ok');
      }
      closeModal();go('users');
    }catch(e){toast(e.message,'err');ok.disabled=false}
  };
  openModal(editing?('Modifier '+u.username):(isOwner()?'Ajouter un utilisateur':'Ajouter un sous-revendeur'),wrap,[ok]);
}
/* ---------- messagerie Telegram ---------- */
let TG={tab:'users',search:'',conv:null,convId:null};
async function renderTelegram(c){
  const tabs=h('div','tabs');
  [['users','Utilisateurs'],['requests','Demandes d\'acces'],['convs','Conversations']].forEach(([v,t])=>{
    const b=h('button',TG.tab===v?'active':'',t);b.type='button';b.onclick=()=>{TG.tab=v;go('telegram')};tabs.appendChild(b);
  });
  c.appendChild(tabs);
  if(TG.tab==='users'){
    const card=h('div','card');card.appendChild(h('h3','','Utilisateurs Telegram enregistres'));
    const si=document.createElement('input');si.placeholder='Rechercher nom, @username ou ID...';si.value=TG.search;
    let tm=null;si.oninput=()=>{clearTimeout(tm);tm=setTimeout(()=>{TG.search=si.value;go('telegram')},300)};
    card.appendChild(field('Recherche',si));
    const data=await api('tg_users',{search:TG.search||null});
    if(!data.length)card.appendChild(h('div','empty','Aucun utilisateur Telegram enregistre.'));
    else{
      const t=document.createElement('table');t.innerHTML='<thead><tr><th>Nom</th><th>@username</th><th>ID</th><th>Premiere visite</th><th>Derniere activite</th><th>Role</th><th>Statut</th><th>Actions</th></tr></thead>';
      const body=document.createElement('tbody');
      data.forEach(u=>{
        const tr=document.createElement('tr');
        [((u.first_name||'')+' '+(u.last_name||'')).trim()||'-',u.username?'@'+u.username:'-',u.tg_id,u.first_seen,u.last_seen,u.role].forEach(v=>{const td=document.createElement('td');td.textContent=v;tr.appendChild(td)});
        const st=document.createElement('td');
        if(u.blocked)st.appendChild(badge('Bot bloque','danger'));
        else if(u.authorized)st.appendChild(badge('Autorise','ok'));
        else st.appendChild(badge('Non autorise','warn'));
        tr.appendChild(st);
        const tdA=document.createElement('td');const acts=h('div','actions');
        const bm=h('button','btn sm','Message');bm.type='button';bm.onclick=async()=>{try{const cv=await api('conv_open',{tg_id:u.tg_id});TG.tab='convs';TG.convId=cv.id;TG.conv=u;go('telegram')}catch(e){toast(e.message,'err')}};acts.appendChild(bm);
        const ba=h('button','btn '+(u.authorized?'ghost':'teal')+' sm',u.authorized?'Revoquer':'Autoriser');ba.type='button';
        ba.onclick=async()=>{try{const r=await api('tg_authorize',{tg_id:u.tg_id,authorize:!u.authorized});toast(r,'ok');go('telegram')}catch(e){toast(e.message,'err')}};acts.appendChild(ba);
        tdA.appendChild(acts);tr.appendChild(tdA);body.appendChild(tr);
      });
      t.appendChild(body);card.appendChild(t);
    }
    c.appendChild(card);
  }else if(TG.tab==='requests'){
    const card=h('div','card');card.appendChild(h('h3','','Demandes d\'acces en attente'));
    const data=await api('tg_requests',{status:'pending'});
    if(!data.length)card.appendChild(h('div','empty','Aucune demande en attente.'));
    data.forEach(r=>{
      const box=h('div','card');
      const kv=h('div','kv');
      [['Nom',r.first_name||'-'],['@username',r.tg_username?'@'+r.tg_username:'-'],['ID Telegram',r.tg_id],['Date',r.ts]].forEach(([k,v])=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',v));kv.appendChild(i)});
      box.appendChild(kv);box.appendChild(h('div','empty','Message: '+r.message));
      const acts=h('div','actions');const ok=h('button','btn teal sm','Accepter');ok.type='button';
      ok.onclick=async()=>{try{const x=await api('tg_request_resolve',{id:r.id,accept:true});toast(x.message,'ok');go('telegram')}catch(e){toast(e.message,'err')}};
      const no=h('button','btn danger sm','Refuser');no.type='button';
      no.onclick=async()=>{try{const x=await api('tg_request_resolve',{id:r.id,accept:false});toast(x.message,'ok');go('telegram')}catch(e){toast(e.message,'err')}};
      acts.appendChild(ok);acts.appendChild(no);box.appendChild(acts);card.appendChild(box);
    });
    c.appendChild(card);
  }else{
    const convs=await api('conv_list',{});
    const layout=h('div','chat');
    const left=h('div','card');left.appendChild(h('h3','','Conversations'));
    const list=h('div','scroll-list');
    if(!convs.length)list.appendChild(h('div','empty','Aucune conversation.'));
    convs.forEach(cv=>{
      const p=h('div','pick'+(TG.convId===cv.id?' active':''));
      const l=h('div');l.appendChild(h('b','',(cv.first_name||'Utilisateur')+' '+(cv.tg_username?'@'+cv.tg_username:'')));
      const sub=h('small','',cv.status==='open'?'Ouverte':'Fermee');
      sub.style.display='block';l.appendChild(sub);p.appendChild(l);
      const right=h('div');right.appendChild(badge(cv.status==='open'?'ouverte':'fermee',cv.status==='open'?'ok':'warn'));p.appendChild(right);
      p.onclick=async()=>{
        if(cv.status!=='open'){TG.convId=cv.id;TG.conv={first_name:cv.first_name,tg_id:cv.tg_id};TG.readonly=true;go('telegram');return}
        TG.convId=cv.id;TG.conv={first_name:cv.first_name,tg_id:cv.tg_id};TG.readonly=false;go('telegram');
      };
      list.appendChild(p);
    });
    left.appendChild(list);layout.appendChild(left);
    const right=h('div','card');
    if(!TG.convId){right.appendChild(h('div','empty','Selectionnez une conversation ou ouvrez-en une depuis l\'onglet Utilisateurs.'));}
    else{
      const header=h('h3','','Conversation avec '+(TG.conv?TG.conv.first_name:'')+' (ID '+TG.conv.tg_id+')');
      right.appendChild(header);
      const msgs=await api('conv_messages',{conv_id:TG.convId});
      const box=h('div','scroll-list');box.id='msgBox';
      msgs.forEach(m=>{
        const d=h('div','msg '+(m.direction==='out'?'out':'in')+(m.delivered?'':' fail'));
        d.appendChild(document.createTextNode(m.text));
        d.appendChild(h('small','',m.ts+(m.direction==='out'?(' · '+m.sender+(m.delivered?'':' · non delivre')):'')));
        box.appendChild(d);
      });
      if(!msgs.length)box.appendChild(h('div','empty','Aucun message.'));
      right.appendChild(box);
      if(TG.readonly){right.appendChild(h('div','empty','Conversation fermee : les nouveaux messages ne seront pas envoyes. Ouvrez une nouvelle conversation.'));}
      else{
        const sendRow=h('div','row');
        const ta=document.createElement('textarea');ta.rows=2;ta.placeholder='Votre message...';
        const sb=h('button','btn','Envoyer');sb.type='button';
        sb.onclick=async()=>{
          if(!ta.value.trim()){toast('Message vide','err');return}
          sb.disabled=true;
          try{const r=await api('conv_send',{conv_id:TG.convId,text:ta.value});toast(r,'ok');go('telegram')}
          catch(e){toast(e.message,'err');sb.disabled=false}
        };
        sendRow.appendChild(field('Message',ta));sendRow.appendChild(sb);right.appendChild(sendRow);
        const closeB=h('button','btn ghost sm','Terminer la conversation');closeB.type='button';
        closeB.onclick=()=>confirmBox('Fermer la conversation','Apres fermeture, aucun nouveau message ne pourra etre envoye vers cette conversation.',async()=>{
          try{await api('conv_close',{conv_id:TG.convId});toast('Conversation fermee','ok');TG.readonly=true;TG.convId=null;go('telegram')}catch(e){toast(e.message,'err')}
        },'Fermer');
        right.appendChild(closeB);
      }
    }
    layout.appendChild(right);c.appendChild(layout);
  }
}
/* ---------- journal ---------- */
async function renderAudit(c){
  const data=await api('audit_list',{limit:250});
  const card=h('div','card');card.appendChild(h('h3','','Journal des operations'));
  const t=document.createElement('table');t.innerHTML='<thead><tr><th>Date</th><th>Auteur</th><th>Role</th><th>Action</th><th>Cible</th><th>Resultat</th><th>Detail</th></tr></thead>';
  const body=document.createElement('tbody');
  data.forEach(r=>{
    const tr=document.createElement('tr');
    [r.ts,r.actor,r.role,r.action,r.target,r.result,r.detail].forEach(v=>{const td=document.createElement('td');td.textContent=v||'';tr.appendChild(td)});
    body.appendChild(tr);
  });
  t.appendChild(body);card.appendChild(t);c.appendChild(card);
}
/* ---------- sauvegardes ---------- */
async function renderBackups(c){
  const card=h('div','card');
  const head=h('h3','','Sauvegardes completes');card.appendChild(head);
  const wrap=document.createElement('div');wrap.className='form-grid';
  const pass=document.createElement('input');pass.type='password';pass.placeholder='Phrase secrete (chiffrement AES-256, recommandee)';
  const note=document.createElement('input');note.placeholder='Note';
  wrap.appendChild(field('Phrase secrete (optionnelle)',pass));wrap.appendChild(field('Note',note));
  card.appendChild(wrap);
  const btn=h('button','btn','Creer une sauvegarde');btn.type='button';
  btn.onclick=async()=>{btn.disabled=true;try{const r=await api('backup_create',{passphrase:pass.value,note:note.value});toast('Sauvegarde creee: '+r.name+' ('+fmtBytes(r.size)+')','ok');go('backups')}catch(e){toast(e.message,'err');btn.disabled=false}};
  card.appendChild(btn);c.appendChild(card);
  const list=await api('backups_list');
  const lc=h('div','card');lc.appendChild(h('h3','','Archives disponibles'));
  if(!list.length)lc.appendChild(h('div','empty','Aucune sauvegarde.'));
  list.forEach(b=>{
    const row=h('div','copy-row');
    const tx=h('div','txt');tx.appendChild(h('b','',b.name));tx.appendChild(h('div','mono',b.modified+' · '+fmtBytes(b.size)+(b.encrypted?' · chiffree':'')));
    row.appendChild(tx);
    const rb=h('button','btn amber sm','Restaurer');rb.type='button';
    rb.onclick=()=>openRestore(b);row.appendChild(rb);lc.appendChild(row);
  });
  lc.appendChild(h('div','empty','La restauration verifie SHA-256, cree une sauvegarde prealable, adapte le domaine et les ports au serveur cible et revient en arriere en cas d\'echec.'));
  c.appendChild(lc);
}
function openRestore(b){
  const wrap=document.createElement('div');
  wrap.appendChild(h('p','','Restaurer '+b.name+' ? Cette operation remplace la base (clients, revendeurs, configurations, comptes Telegram). Un retour arriere automatique est cree avant.'));
  const pass=document.createElement('input');pass.type='password';pass.placeholder='Phrase secrete si archive chiffree';
  if(b.encrypted)wrap.appendChild(field('Phrase secrete',pass));
  const ok=h('button','btn danger','Restaurer');ok.type='button';
  ok.onclick=()=>confirmBox('Confirmer la restauration','La plateforme va etre remplacee par le contenu de '+b.name+'.',async()=>{
    try{
      const r=await api('backup_restore',{name:b.name,passphrase:pass.value});
      const rep=document.createElement('div');
      const kv=h('div','kv');
      Object.keys(r.counts||{}).forEach(k=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',r.counts[k]));kv.appendChild(i)});
      rep.appendChild(kv);
      if((r.warnings||[]).length)rep.appendChild(h('div','empty','Avertissements: '+r.warnings.join(' | ')));
      if((r.adapted_configs||[]).length)rep.appendChild(h('div','empty','Configurations adaptees: '+r.adapted_configs.map(x=>x.config+': '+x.action).join(' | ')));
      openModal('Rapport de restauration',rep);
      toast(r.message,'ok');
    }catch(e){toast(e.message,'err')}
  },'Restaurer');
  openModal('Restaurer une sauvegarde',wrap,[ok]);
}
/* ---------- services ---------- */
async function renderServices(c){
  const d=await api('status');
  const card=h('div','card');card.appendChild(h('h3','','Services du serveur'));
  const kv=h('div','kv');
  Object.keys(d.services||{}).forEach(k=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',d.services[k]));kv.appendChild(i)});
  card.appendChild(kv);
  const acts=h('div','actions');acts.style.marginTop='12px';
  const svc=selectEl(Object.keys(d.services||{}).map(k=>({v:k,t:k})),'xray');
  acts.appendChild(svc);
  ['start','restart','stop'].forEach(op=>{
    const b=h('button','btn '+(op==='stop'?'danger':op==='restart'?'amber':'teal')+' sm',op);b.type='button';
    b.onclick=()=>confirmBox('Service '+op,'Appliquer '+op+' sur '+svc.value+' ?',async()=>{const r=await api('service_action',{service:svc.value,op:op});toast(r,'ok');go('services')},'Confirmer');
    acts.appendChild(b);
  });
  card.appendChild(acts);c.appendChild(card);
  const logc=h('div','card');logc.appendChild(h('h3','','Journaux'));
  const kind=selectEl([{v:'xray',t:'Xray'},{v:'access',t:'Xray access'},{v:'nginx',t:'Nginx'},{v:'panel',t:'Panel'},{v:'bot',t:'Bot'},{v:'system',t:'System'}],'xray');
  const out=h('pre','log','Choisissez un journal...');
  kind.onchange=async()=>{try{out.textContent=await api('logs_get',{kind:kind.value,lines:120})}catch(e){out.textContent=e.message}};
  logc.appendChild(field('Source',kind));logc.appendChild(out);c.appendChild(logc);
}
/* ---------- panel & domaine ---------- */
async function renderPanel(c){
  const info=await api('panel_info');
  const card=h('div','card');card.appendChild(h('h3','','Panel web'));
  const kv=h('div','kv');
  [['URL',info.url],['Ecoute locale',info.listen],['Fichier identifiants',info.credentials_file||'(genere a l\'installation)']].forEach(([k,v])=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',v));kv.appendChild(i)});
  card.appendChild(kv);
  card.appendChild(h('div','empty','Les identifiants du panel et du terminal ne sont jamais exposes aux revendeurs ni au bot.'));
  c.appendChild(card);
  const dc=h('div','card');dc.appendChild(h('h3','','Domaine du serveur'));
  const inp=document.createElement('input');inp.placeholder='exemple.com';
  inp.value=S.me.domain||'';
  try{const st=await api('status');inp.value=st.domain||''}catch(e){}
  dc.appendChild(field('Domaine',inp));
  const ok=h('button','btn','Enregistrer le domaine');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{const r=await api('domain_set',{domain:inp.value.trim()});toast(r,'ok')}catch(e){toast(e.message,'err');ok.disabled=false}};
  dc.appendChild(ok);c.appendChild(dc);
  const cc=h('div','card');cc.appendChild(h('h3','','Certificat TLS (Let\'s Encrypt / acme.sh)'));
  const cinfo=h('div','', '');cc.appendChild(cinfo);
  const cacts=h('div','actions');cacts.style.marginTop='10px';
  const bRef=h('button','btn ghost sm','Verifier le certificat');bRef.type='button';
  const bIss=h('button','btn sm','Emettre / renouveler (Let\'s Encrypt)');bIss.type='button';
  const bRen=h('button','btn amber sm','Renouveler maintenant (acme)');bRen.type='button';
  [bRef,bIss,bRen].forEach(b=>cacts.appendChild(b));
  const cstat=badge('Verification...','warn');cacts.insertBefore(cstat,bRef);
  cc.appendChild(cacts);
  c.appendChild(cc);
  async function loadCert(){
    clear(cinfo);cinfo.appendChild(h('div','empty','Chargement...'));
    try{
      const ci=await api('cert_info');clear(cinfo);
      const lines=h('div','lic-lines');
      const add=(k,v)=>{const r=h('div','lic-line');r.appendChild(h('b','',k));r.appendChild(h('span','',v===undefined||v===null||v===''?'-':String(v)));lines.appendChild(r)};
      add('Domaine',ci.domain);add('Valide',ci.valid?'Oui':'Non');add('Correspond au domaine',ci.matches_domain?'Oui':'Non');
      add('Expire le',ci.not_after);add('Jours restants',ci.days_left);add('Sujet',ci.subject);add('Emetteur',ci.issuer);add('Fichier',ci.cert);
      cinfo.appendChild(lines);
      if(ci.error)cinfo.appendChild(h('div','empty',ci.error));
      cstat.textContent=ci.valid&&ci.matches_domain?'Certificat valide':'Certificat a corriger';
      cstat.className='badge '+(ci.valid&&ci.matches_domain?'ok':'warn');
    }catch(e){clear(cinfo);cinfo.appendChild(h('div','empty',e.message))}
  }
  bRef.onclick=()=>loadCert();
  bIss.onclick=()=>confirmBox('Certificat TLS','Demander ou renouveler le certificat Let\'s Encrypt pour le domaine courant ? Cette operation peut prendre quelques dizaines de secondes.',async()=>{
    bIss.disabled=true;bIss.innerHTML='<span class="spin"></span>Emission...';
    try{const r=await api('cert_issue',{domain:inp.value.trim()});toast(r.message||r,'ok');await loadCert();}catch(e){toast(e.message,'err')}
    finally{bIss.disabled=false;bIss.textContent='Emettre / renouveler (Let\'s Encrypt)'}
  },'Lancer');
  bRen.onclick=()=>confirmBox('Renouvellement','Forcer le renouvellement du certificat avec acme.sh ?',async()=>{
    bRen.disabled=true;bRen.innerHTML='<span class="spin"></span>Renouvellement...';
    try{const r=await api('cert_renew');toast(r.message||r,'ok');await loadCert();}catch(e){toast(e.message,'err')}
    finally{bRen.disabled=false;bRen.textContent='Renouveler maintenant (acme)'}
  },'Renouveler');
  ok.onclick=async()=>{
    ok.disabled=true;
    try{const r=await api('domain_set',{domain:inp.value.trim()});toast(r,'ok');await loadCert();}
    catch(e){toast(e.message,'err')}
    ok.disabled=false;
  };
  await loadCert();
}
/* ---------- licence & systeme ---------- */
async function renderLicense(c){
  const lic=await api('license_status');
  const card=h('div','card');card.appendChild(h('h3','','Licence CONTINENT TUNNEL'));
  const map={valid:['Valide','ok'],expired:['Expiree','danger'],ip_denied:['IP non autorisee','danger'],unknown_key:['Cle inconnue','danger'],suspended:['Suspendue','danger'],unverified:['Non verifiee','warn'],invalid_format:['Format invalide','danger'],missing:['Absente','danger']};
  const st=map[lic.status]||[lic.status||'Inconnue','warn'];
  const lines=h('div','lic-lines');
  const add=(k,v)=>{const r=h('div','lic-line');r.appendChild(h('b','',k));r.appendChild(h('span','',v===undefined||v===null||v===''?'-':String(v)));lines.appendChild(r)};
  add('Statut',st[0]);add('Expiration',(lic.expires||'-')+(lic.days_left!==null&&lic.days_left!==undefined?(' ('+lic.days_left+' j)'):''));
  add('Cle',lic.key);add('Client',lic.customer);add('IP du serveur',lic.ip);add('IP autorisees',(lic.ips||[]).join(', '));
  add('Source',lic.source);add('Derniere verification',lic.last_check_at);
  if(lic.remote_error)add('Note reseau',lic.remote_error);
  if(lic.expired_since)add('Expiration constatee depuis',lic.expired_since);
  card.appendChild(lines);
  if(lic.message)card.appendChild(h('div','empty',lic.message));
  card.appendChild(h('div','empty','La cle privee de signature reste hors du depot. La source centrale est verifiee regulierement (cache signe local en cas de panne reseau).'));
  const chk=h('button','btn','Verifier la licence maintenant');chk.type='button';
  chk.onclick=async()=>{chk.disabled=true;chk.innerHTML='<span class="spin"></span>Verification...';try{const r=await api('license_check');toast(r.message||('Licence: '+r.status),r.valid?'ok':'err');if(!r.valid)showLicense(r);else go('license');}catch(e){toast(e.message,'err');chk.disabled=false;chk.textContent='Verifier la licence maintenant'}};
  const row=h('div','row');row.appendChild(chk);card.appendChild(row);c.appendChild(card);
  const up=await api('update_status');
  const uc=h('div','card');uc.appendChild(h('h3','','Mises a jour'));
  const ul=h('div','lic-lines');
  const uadd=(k,v)=>{const r=h('div','lic-line');r.appendChild(h('b','',k));r.appendChild(h('span','',v===undefined||v===null||v===''?'-':String(v)));ul.appendChild(r)};
  uadd('Version installee',up.installed);uadd('Version disponible',up.error?'inconnue':up.available);
  uadd('Version minimale autorisee',up.minimum_version);uadd('Mise a jour obligatoire',up.mandatory?'Oui':'Non');
  uadd('Mise a jour requise',up.update_required?'Oui':'Non');uadd('Canal',up.channel);uadd('Publiee le',up.released);
  uadd('Notes',up.notes);uadd('Source',up.source);uadd('Verifie le',up.checked_at);
  uc.appendChild(ul);
  if(up.error)uc.appendChild(h('div','empty',up.error));
  if(up.update_available){
    const ba=h('button','btn amber','Appliquer la mise a jour '+up.available);ba.type='button';
    ba.onclick=()=>confirmBox('Mise a jour','Une sauvegarde et un rollback automatique sont effectues. Le panel et les services concernes peuvent redemarrer pendant l\'operation. Continuer ?',async()=>{
      ba.disabled=true;ba.innerHTML='<span class="spin"></span>Mise a jour en cours...';
      try{const r=await api('update_apply');toast(r,'ok');setTimeout(()=>location.reload(),1500);}catch(e){toast(e.message,'err');ba.disabled=false;ba.textContent='Appliquer la mise a jour '+up.available}
    },'Mettre a jour');
    uc.appendChild(ba);
  }else if(!up.error){uc.appendChild(badge('Serveur a jour','ok'));}
  c.appendChild(uc);
  try{
    const stt=await api('status');
    const sc=h('div','card');sc.appendChild(h('h3','','Systeme & securite'));
    const sl=h('div','lic-lines');
    const sadd=(k,v)=>{const r=h('div','lic-line');r.appendChild(h('b','',k));r.appendChild(h('span','',v===undefined||v===null||v===''?'-':String(v)));sl.appendChild(r)};
    sadd('Domaine',stt.domain||'-');
    Object.keys(stt.services||{}).forEach(k=>sadd('Service '+k,stt.services[k]));
    if(stt.uptime!==undefined)sadd('Uptime (s)',stt.uptime);
    if(stt.mem_total)sadd('Memoire disponible',fmtBytes(stt.mem_available)+' / '+fmtBytes(stt.mem_total));
    if(stt.disk_total)sadd('Disque libre',fmtBytes(stt.disk_free)+' / '+fmtBytes(stt.disk_total));
    sc.appendChild(sl);c.appendChild(sc);
  }catch(e){}
}
/* ---------- profil ---------- */
async function renderProfile(c){
  const p=await api('profile');
  const card=h('div','card');card.appendChild(h('h3','','Mon profil'));
  const kv=h('div','kv');
  [['Utilisateur',p.username],['Role',roleLabel(p.role)],['Expiration',p.expires_at||'Jamais'],['Duree max par compte',(p.max_days||'illimitee')+' j']].forEach(([k,v])=>{const i=h('div','item');i.appendChild(h('small','',k));i.appendChild(h('b','',v));kv.appendChild(i)});
  card.appendChild(kv);c.appendChild(card);
  const pc=h('div','card');pc.appendChild(h('h3','','Changer mon mot de passe'));
  const oldp=document.createElement('input');oldp.type='password';const newp=document.createElement('input');newp.type='password';
  pc.appendChild(field('Mot de passe actuel',oldp));pc.appendChild(field('Nouveau mot de passe',newp));
  const ok=h('button','btn','Modifier');ok.type='button';
  ok.onclick=async()=>{ok.disabled=true;try{const r=await api('password_change',{old_password:oldp.value,new_password:newp.value});toast(r,'ok');oldp.value='';newp.value=''}catch(e){toast(e.message,'err')}ok.disabled=false};
  pc.appendChild(ok);c.appendChild(pc);
  const out=h('div','card');const lo=h('button','btn danger','Se deconnecter');lo.type='button';lo.onclick=logout;out.appendChild(lo);c.appendChild(out);
}
$('menuToggle').onclick=()=>$('sidebar').classList.toggle('open');
api('profile').then(()=>startApp()).catch(()=>showLogin());
</script></body></html>
"""


# ---------------------------------------------------------------------------
# Serveur HTTP
# ---------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    server_version = "ContinentPanel/2.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, code, body, ctype="application/json", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; "
            "style-src 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except Exception:
            pass

    def _token(self):
        raw = self.headers.get("Cookie", "")
        c = cookies.SimpleCookie()
        try:
            c.load(raw)
        except Exception:
            return None
        m = c.get("ct_session")
        return m.value if m else None

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if n < 0 or n > 131072:
            return None
        try:
            raw = self.rfile.read(n).decode("utf-8") if n else "{}"
            data = json.loads(raw or "{}")
        except Exception:
            return None
        return data if isinstance(data, dict) else None

    def _ip(self):
        peer = self.client_address[0]
        if peer in ("127.0.0.1", "::1"):
            return self.headers.get("X-Real-IP") or peer
        return peer

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, PAGE, "text/html")
        if path == "/api/health":
            return self._send(200, {"ok": True, "app": "continent-tunnel"})
        if path == "/api/me":
            s = get_session(self._token())
            if not s:
                return self._send(401, {"ok": False, "error": "Non connecte."})
            return self._send(200, {"ok": True, "user": s["username"], "role": s["role"]})
        return self._send(404, {"ok": False, "error": "Introuvable."})

    def do_POST(self):
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return self._send(404, {"ok": False, "error": "Introuvable."})
        action = path[5:]
        if self.headers.get("X-Requested-With") != "continentpanel":
            return self._send(403, {"ok": False, "error": "Requete refusee."})
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return self._send(415, {"ok": False, "error": "Type de contenu refuse."})
        data = self._body()
        if data is None:
            return self._send(400, {"ok": False, "error": "Requete invalide."})
        ip = self._ip()
        if action == "login":
            ok, res = core.authenticate(str(data.get("username", "")),
                                        str(data.get("password", "")), ip=ip)
            if not ok:
                code = 429 if "Trop de tentatives" in str(res) else 401
                return self._send(code, {"ok": False, "error": res})
            token = new_session(res["username"])
            cookie = ("ct_session=%s; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=%d"
                      % (token, SESSION_TTL))
            store.audit(res["username"], res["role"], "login", ip or "", "ok")
            return self._send(200, {"ok": True, "user": res["username"], "role": res["role"]},
                              extra=[("Set-Cookie", cookie)])
        if action == "logout":
            drop_session(self._token())
            return self._send(200, {"ok": True},
                              extra=[("Set-Cookie",
                                      "ct_session=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0")])
        user = get_session(self._token())
        if not user:
            return self._send(401, {"ok": False, "error": "Non connecte."})
        # Licence : les actions protegees sont bloquees si la licence est invalide.
        if action not in ("profile", "password_change", "license_status", "license_check"):
            try:
                import license_core
                _ok_lic, _lic = license_core.guard()
            except Exception as _exc:
                _ok_lic, _lic = False, {"status": "unverified", "valid": False,
                                         "message": "Verification de licence impossible: %s" % _exc}
            if not _ok_lic:
                return self._send(403, {"ok": False, "locked": True, "license": _lic,
                                        "error": _lic.get("message") or "Licence invalide."})
        try:
            ok, res = do_action(user, action, data)
        except PermissionError as exc:
            return self._send(403, {"ok": False, "error": str(exc)})
        except ValueError as exc:
            return self._send(400, {"ok": False, "error": str(exc)})
        except Exception as exc:
            sys.stderr.write("Erreur action %s: %s\n%s\n" % (action, exc, traceback.format_exc()))
            return self._send(500, {"ok": False, "error": "Erreur interne."})
        if ok:
            return self._send(200, {"ok": True, "data": res})
        return self._send(200, {"ok": False, "error": res if isinstance(res, str) else json.dumps(res)})


def init_config():
    """Cree le proprietaire du panel (mot de passe aleatoire) et les configs par defaut."""
    store.init_db()
    import xray_core
    try:
        xray_core.ensure_defaults()
    except Exception as exc:
        sys.stderr.write("Initialisation configs: %s\n" % exc)
    try:
        core.sync_domain_setting()
    except Exception as exc:
        sys.stderr.write("Synchronisation domaine: %s\n" % exc)
    # Migration de l'ancien config.json (utilisateurs) vers la base unifiee.
    legacy = _load_panel_cfg()
    migrated = []
    for uname, info in (legacy.get("users") or {}).items():
        if store.get_user(uname):
            continue
        pw = info.get("pw", "")
        role = info.get("role", "reseller")
        if role not in store.ROLES:
            role = "reseller"
        store_pw = pw if str(pw).startswith("pbkdf2$") else store.hash_password(secrets.token_urlsafe(12))
        with store.transaction() as con:
            con.execute(
                "INSERT OR IGNORE INTO users(username,pw,role,parent,max_days,quota_days,"
                "quota_days_used,quota_accounts,expires_at,status,created_by,created_at) "
                "VALUES(?,?,?,NULL,?,0,0,0,NULL,'active','migration',?)",
                (uname, store_pw, role, int(info.get("max_days", 0) or 0), store.now()))
        migrated.append(uname)
    creds_path = os.path.join(store.PANEL_DATA_DIR, "credentials.txt")
    display = None
    if not store.query("SELECT 1 FROM users WHERE role='owner'"):
        pw = secrets.token_urlsafe(12)
        core.create_user("admin", pw, role="owner", max_days=0, created_by="install")
        os.makedirs(store.PANEL_DATA_DIR, exist_ok=True)
        with open(creds_path, "w", encoding="utf-8") as f:
            f.write("Panel CONTINENT TUNNEL\nUtilisateur: admin\nMot de passe: %s\n" % pw)
        try:
            os.chmod(creds_path, 0o600)
        except OSError:
            pass
        display = "admin / %s" % pw
    elif not os.path.exists(creds_path):
        os.makedirs(store.PANEL_DATA_DIR, exist_ok=True)
        with open(creds_path, "w", encoding="utf-8") as f:
            f.write("Panel CONTINENT TUNNEL\nUtilisateur: admin\n"
                    "Mot de passe: (defini lors de l'installation, non recuperable)\n")
        try:
            os.chmod(creds_path, 0o600)
        except OSError:
            pass
    if migrated:
        sys.stderr.write("Utilisateurs migres: %s\n" % ", ".join(migrated))
    if display:
        print(display)


def migrate_bot_data():
    """Importe les anciens fichiers du bot (resellers/visitors/convs) vers la base."""
    store.init_db()
    try:
        import os as _os
        bdir = store.BOT_DIR
        resellers = {}
        rpath = _os.path.join(bdir, "resellers.json")
        if _os.path.exists(rpath):
            with open(rpath, "r", encoding="utf-8") as f:
                resellers = json.load(f)
        vpath = _os.path.join(bdir, "visitors.json")
        visitors = {}
        if _os.path.exists(vpath):
            with open(vpath, "r", encoding="utf-8") as f:
                visitors = json.load(f)
        for tg_id, info in resellers.items():
            try:
                tid = int(tg_id)
            except ValueError:
                continue
            if not store.query_one("SELECT 1 FROM tg_users WHERE tg_id=?", (tid,)):
                added = info.get("added_datetime") or ((info.get("added_date") or "") + " 00:00:00")
                with store.transaction() as con:
                    con.execute(
                        "INSERT OR IGNORE INTO tg_users(tg_id,first_name,username,first_seen,last_seen,"
                        "authorized,notified) VALUES(?,?,?,?,?,1,1)",
                        (tid, info.get("alias", str(tid)), "", added.strip(), store.now()))
        for vid, v in visitors.items():
            try:
                tid = int(vid)
            except ValueError:
                continue
            if not store.query_one("SELECT 1 FROM tg_users WHERE tg_id=?", (tid,)):
                with store.transaction() as con:
                    con.execute(
                        "INSERT OR IGNORE INTO tg_users(tg_id,first_name,username,first_seen,last_seen,"
                        "authorized,notified) VALUES(?,?,?,?,?,0,1)",
                        (tid, v.get("first_name", ""), v.get("username", "").replace("N/A", ""),
                         v.get("joined_at", store.now()), v.get("joined_at", store.now())))
    except Exception as exc:
        sys.stderr.write("Migration bot: %s\n" % exc)


def main():
    if sys.argv[1:2] == ["--init"]:
        init_config()
        return
    if sys.argv[1:2] == ["--migrate"]:
        migrate_bot_data()
        return
    if sys.argv[1:2] == ["--serve"] or len(sys.argv) == 1:
        cfg = _load_panel_cfg()
        port = int(cfg.get("port", 8787))
        if len(sys.argv) > 2 and sys.argv[1] == "--port":
            port = int(sys.argv[2])
        srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        srv.daemon_threads = True
        sys.stderr.write("CONTINENT TUNNEL panel ecoute sur 127.0.0.1:%d\n" % port)
        srv.serve_forever()
        return
    sys.stderr.write("Usage: continentpanel.py [--init|--migrate|--serve [--port N]]\n")


if __name__ == "__main__":
    main()
