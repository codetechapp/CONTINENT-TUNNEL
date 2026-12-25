#!/usr/bin/env python3
"""CONTINENT TUNNEL — Telegram bot (§2 of the mission: fully button-driven).

Identity: sober "CONTINENT TUNNEL" — no vendor signature and no crown
symbol in the bot (those belong to the panel only).

- Every screen is built with INLINE BUTTONS. Text input is only used for the
  data the bot explicitly asks for (username, password, message, custom
  duration/quota). No command memorization is required: /start shows the menu.
- Navigation: dynamic main menu built from the REAL permissions returned by the
  backend (a reseller never sees super-admin buttons); protocol sub-menus;
  paginated client lists with refresh; back / cancel / confirm / home buttons;
  confirmation before sensitive operations; navigation sessions expire after
  10 minutes.
- Unauthorized users get a clear message and a "Demander une autorisation /
  Contacter le développeur" button: they write their message, the bot forwards
  it to every super admin (with the sender's Telegram id and Accept / Refuse
  buttons). On acceptance the user is mapped to a panel account and can use the
  bot again — no invented contact, no fake numbers.
- Fixes the former crash-loop ("UnboundLocalError: SECRET referenced before
  assignment"): SECRET is declared global and missing configuration makes the
  bot wait politely instead of exiting.
- ALL business rules live in the backend (/api/bot/action): same database,
  same quotas, same 7-30 day durations, same config attribution, same engine
  provisioning as the panel and the terminal. The bot has NO rules of its own.
"""
import json
import logging
import os
import re
import sys
import time
import urllib.request
import urllib.error

API = os.environ.get("CT_API", "http://127.0.0.1:8000")
SECRET = os.environ.get("CT_BOT_SECRET", "")
SESSION_TTL = 600  # seconds — navigation sessions expire

try:
    import telebot
    from telebot import types
except ImportError:
    telebot = None

SESSIONS = {}  # (chat_id, user_id) -> {"step": str, "data": dict, "expires": float}


def call(action: str, tg_id: int, params: dict | None = None) -> dict:
    """Single gateway to the backend — every rule is enforced there."""
    body = {"tg_id": tg_id, "action": action, "params": params or {}}
    req = urllib.request.Request(
        API + "/api/bot/action",
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "X-Bot-Secret": SECRET},
        method="POST")
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return {"ok": True, "data": json.loads(r.read().decode() or "{}")}
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read().decode())
            detail = payload.get("detail") or payload.get("error")
        except Exception:
            payload, detail = {}, "The backend returned an unreadable error response"
        if isinstance(detail, dict):
            detail = detail.get("message") or "Unexpected backend error"
        code = (e.headers.get("X-Error-Code") if e.headers else None) or payload.get("error_code")
        inc = (e.headers.get("X-Incident-Id") if e.headers else None) or payload.get("incident_id")
        return _safe_error_result(detail, code, inc)
    except Exception as e:  # noqa: BLE001
        # Never expose the backend URL, socket details or a raw exception to
        # Telegram users. The private bot log retains the diagnostic.
        logging.getLogger("ct-bot").error("backend request failed: %r", e)
        return {"ok": False, "error": "Le service backend est injoignable. Réessayez plus tard.",
                "code": "unexpected"}


def fmt_bytes(n):
    if n is None:
        return "Illimité"
    v = float(n)
    for u in ("o", "Ko", "Mo", "Go", "To"):
        if v < 1024 or u == "To":
            return f"{v:.0f} {u}" if u == "o" else f"{v:.1f} {u}"
        v /= 1024


def fmt_date(iso):
    return (iso or "—")[:10]


# §13 — safe, understandable messages per error category. Technical details
# (paths, commands, tracebacks) never leave the backend: they stay in the
# private logs under an incident reference.
ERR_FR = {
    "unexpected": "Une erreur est survenue pendant le traitement de votre demande. L\u2019opération n\u2019a pas pu être terminée.",
    "database": "Une erreur de base de données est survenue. L\u2019opération n\u2019a pas pu être terminée.",
    "protocol": "Le service du protocole n\u2019a pas pu effectuer l\u2019opération. Rien n\u2019a été créé.",
    "configuration": "La configuration du service externe n\u2019a pas pu être appliquée. Aucune modification n\u2019a été conservée.",
    "quota": "Quota insuffisant pour effectuer cette opération.",
    "permission": "Vous n\u2019êtes pas autorisé à effectuer cette opération.",
    "validation": "Les informations fournies sont invalides. Vérifiez-les et réessayez.",
    "dns": "La résolution DNS a échoué. Vérifiez la configuration du domaine sur le VPS.",
    "tls": "Le certificat TLS n’a pas pu être vérifié.",
}

_TECHNICAL_RE = re.compile(
    r"traceback|file \"|line [0-9]+, in|sqlalchemy|\bsql\b|sqlite|"
    r"/etc/|/home/|/root/|systemctl|journalctl|nginx:\s*\[emerg\]|"
    r"fileNotFoundError|permission denied|command not found", re.IGNORECASE)


def _safe_error_result(detail, code=None, inc=None) -> dict:
    """Translate known categories and suppress raw technical output."""
    text = str(detail or "Une erreur est survenue.")
    if code in ERR_FR:
        msg = ERR_FR[code]
    elif _TECHNICAL_RE.search(text):
        msg = ERR_FR["unexpected"]
    else:
        msg = text
    if inc and "incident" not in msg:
        msg += f" (incident {inc})"
    return {"ok": False, "error": msg, "code": code, "incident_id": inc}


# ── sessions (expiration + clean interrupted flows) ──────────────────────────
def skey(m):
    return (m.chat.id, m.from_user.id)


def set_session(m, step: str, data: dict | None = None):
    SESSIONS[skey(m)] = {"step": step, "data": data or {}, "expires": time.time() + SESSION_TTL}


def get_session(m):
    s = SESSIONS.get(skey(m))
    if not s:
        return None
    if s["expires"] < time.time():
        SESSIONS.pop(skey(m), None)
        return None
    return s


def clear_session(m):
    SESSIONS.pop(skey(m), None)


def _kb(rows):
    markup = types.InlineKeyboardMarkup()
    for row in rows:
        markup.row(*[types.InlineKeyboardButton(t, callback_data=c) for t, c in row])
    return markup


HOME = [("🏠 Menu principal", "menu:home")]
BACK_HOME = [[("◀️ Retour", "menu:back"), ("🏠 Menu principal", "menu:home")]]


def main() -> None:
    global SECRET  # real VPS incident: 'SECRET = ...' in main() made it local
    if telebot is None:
        print("pyTelegramBotAPI not installed (pip install pyTelegramBotAPI) — bot cannot start")
        sys.exit(1)
    if not SECRET:
        try:
            with open("/etc/ct/bot.env") as f:
                for line in f:
                    if line.startswith("CT_BOT_SECRET="):
                        os.environ["CT_BOT_SECRET"] = SECRET = line.split("=", 1)[1].strip()
        except OSError:
            pass
    if not SECRET:
        # polite wait, never a crash loop — starts by itself once configured
        print("Bot not configured yet — waiting for setup (panel → Telegram bot).", flush=True)
        while not SECRET:
            time.sleep(60)
            try:
                with open("/etc/ct/bot.env") as f:
                    for line in f:
                        if line.startswith("CT_BOT_SECRET="):
                            SECRET = line.split("=", 1)[1].strip()
                            os.environ["CT_BOT_SECRET"] = SECRET
            except OSError:
                pass
        print("Configuration found — starting…", flush=True)

    def fetch_token():
        try:
            req = urllib.request.Request(API + "/api/bot/token",
                                         headers={"X-Bot-Secret": SECRET})
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode()).get("token")
        except Exception:
            return None

    token = fetch_token() or os.environ.get("CT_BOT_TOKEN", "")
    while not token:
        print("Bot token not set yet — add it in the panel (Telegram bot → Token → Save). "
              "Retrying in 60s.", flush=True)
        time.sleep(60)
        token = fetch_token() or os.environ.get("CT_BOT_TOKEN", "")
    bot = telebot.TeleBot(token)

    # ── low-level helpers ───────────────────────────────────────────────────
    def say(chat_id, text, rows=None):
        return bot.send_message(chat_id, text, reply_markup=_kb(rows) if rows else None)

    def edit(cq, text, rows=None):
        try:
            bot.edit_message_text(text, chat_id=cq.message.chat.id,
                                  message_id=cq.message.message_id,
                                  reply_markup=_kb(rows) if rows else None)
        except Exception:
            say(cq.message.chat.id, text, rows)

    def answer(cq, text=""):
        try:
            bot.answer_callback_query(cq.id, text=text[:180])
        except Exception:
            pass

    def unauthorized(chat_id, error=""):
        clear_session_by_ids(chat_id)
        say(chat_id,
            "⛔ Vous n'êtes pas autorisé à utiliser ce service.\n\n"
            + (f"({error})\n\n" if error else "")
            + "Vous pouvez demander une autorisation : le message sera transmis "
              "au super administrateur, qui pourra l'accepter ou le refuser.",
            [[("📨 Demander une autorisation / Contacter le développeur", "access:ask")],
             [("📋 Suivre ma demande", "access:status")],
             [("⟳ Actualiser", "menu:home")]])

    def clear_session_by_ids(chat_id):
        for k in [k for k in SESSIONS if k[0] == chat_id]:
            SESSIONS.pop(k, None)

    def need_auth(m_or_cq, r):
        chat_id = m_or_cq.chat.id if hasattr(m_or_cq, "chat") else m_or_cq.message.chat.id
        if "not authorized" in (r.get("error") or ""):
            unauthorized(chat_id, r.get("error"))
            return True
        say(chat_id, f"⛔ {r.get('error')}")
        return False

    # ── dynamic main menu (buttons ONLY from real permissions) ──────────────
    def show_home(chat_id, user_id, edit_cq=None):
        r = call("summary", user_id)
        if not r["ok"]:
            if edit_cq is not None:
                need_auth(edit_cq, r)
            else:
                if "not authorized" in (r.get("error") or ""):
                    unauthorized(chat_id)
                else:
                    say(chat_id, f"⛔ {r.get('error')}")
            return
        d = r["data"]
        perm = d.get("permissions") or {}
        role_fr = {"super_admin": "Super administrateur", "admin": "Administrateur",
                   "reseller": "Revendeur", "sub_reseller": "Sous-revendeur",
                   "client": "Client"}.get(d["role"], d["role"])
        text = (f"👋 Bonjour {d['user']}\n"
                f"Rôle : {role_fr}\n"
                f"Clients visibles : {d['clients']}\n"
                f"Quota restant : {fmt_bytes(d['quota_remaining_bytes'])}")
        rows = [[("👤 Mon compte", "acct:show")]]
        if d["role"] != "client":
            rows.append([("📡 Protocoles", "menu:protocols"), ("👥 Clients", "menu:clients")])
        if perm.get("can_view_users"):
            rows.append([("🏢 Comptes & revendeurs", "menu:users")])
        if perm.get("creatable_roles"):
            rows.append([("➕ Créer un compte", "menu:create_account")])
        if perm.get("can_manage_bot"):
            rows.append([("📨 Demandes d'accès", "menu:access_requests"),
                         ("👥 Utilisateurs du bot", "menu:bot_users")])
        if d["role"] != "client":
            rows.append([("📊 Statistiques", "menu:stats")])
        rows.append([("⟳ Actualiser", "menu:home")])
        if edit_cq is not None:
            edit(edit_cq, text, rows)
        else:
            say(chat_id, text, rows)

    # ── account / profile ───────────────────────────────────────────────────
    def show_account(cq):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("summary", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        d = r["data"]
        edit(cq, f"👤 {d['user']}\nRôle : {d['role']}\n"
                 f"Quota restant : {fmt_bytes(d['quota_remaining_bytes'])}\n"
                 f"Protocoles autorisés : {', '.join(d['protocols']) or '—'}",
             BACK_HOME)

    # ── protocols navigation ────────────────────────────────────────────────
    def show_protocols(cq):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("protocols", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        d = r["data"]
        protos = d.get("protocols") or []
        if not protos:
            return edit(cq, "Aucune configuration ne vous est attribuée.\n"
                            "Demandez au super administrateur de vous en attribuer une.", BACK_HOME)
        rows = [[(p, f"proto:{p}")] for p in protos]
        rows += BACK_HOME
        edit(cq, "📡 Protocoles disponibles pour votre compte :", rows)

    def show_protocol(cq, proto):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("protocols", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        d = r["data"]
        cfgs = [c for c in d["configs"] if c["protocol"] == proto]
        wired = proto in d.get("creation_wired", [])
        text = f"📡 {proto}\nConfigurations : {len(cfgs)}"
        rows = []
        if cfgs:
            text += "\n\n" + "\n".join(
                f"• {c['name']} — {c['transport'] or 'raw'}"
                + (f" · path {c['path']}" if c.get("path") else "")
                + (f" · ports {c['ports']}" if c.get("ports") else "") for c in cfgs)
        if wired and cfgs:
            rows.append([("➕ Créer un identifiant", f"create:start:{proto}")])
        rows.append([("👥 Clients de ce protocole", f"clients:proto:{proto}:1")])
        rows += [[("◀️ Retour", "menu:protocols")]] + BACK_HOME[1:]
        edit(cq, text, rows)

    # ── interactive client creation (step by step, buttons) ─────────────────
    def start_create(cq, proto):
        r = call("protocols", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        cfgs = [c for c in r["data"]["configs"] if c["protocol"] == proto]
        if not cfgs:
            return edit(cq, "Aucune configuration pour ce protocole.", BACK_HOME)
        set_session(cq.message, "create_cfg", {"proto": proto})
        rows = [[(c["name"], f"create:cfg:{c['id']}")] for c in cfgs]
        rows += [[("◀️ Annuler", "menu:protocols")]]
        edit(cq, f"Création {proto} — 1/6 : choisissez la configuration :", rows)

    def create_pick_config(cq, cfg_id):
        s = get_session(cq.message)
        if not s:
            return edit(cq, "Session expirée — recommencer.", BACK_HOME)
        proto = s["data"]["proto"]
        r = call("protocols", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        cfg = next((c for c in r["data"]["configs"] if c["id"] == cfg_id), None)
        if not cfg:
            return edit(cq, "Configuration introuvable.", BACK_HOME)
        data = {"proto": proto, "config_id": cfg_id, "config_name": cfg["name"],
                "transport": cfg.get("transport")}
        set_session(cq.message, "create_username", data)
        edit(cq, f"Configuration : {cfg['name']} ({cfg['protocol']})\n"
                 f"2/6 : entrez le nom d'utilisateur (identifiant VPN) :",
             [[("◀️ Annuler", "menu:protocols")]])
        msg = say(cq.message.chat.id, "Tapez le nom d'utilisateur, ou /cancel pour annuler.")
        bot.register_next_step_handler(msg, on_username)

    def on_username(m):
        s = get_session(m)
        if not s or s["step"] != "create_username":
            return show_home(m.chat.id, m.from_user.id)
        username = (m.text or "").strip()
        if not username:
            return say(m.chat.id, "Nom vide — recommencez la création depuis le menu.", BACK_HOME)
        s["data"]["username"] = username
        proto = s["data"]["proto"]
        set_session(m, "create_password", s["data"])
        if proto in ("SSH", "UDP-Custom", "ZiVPN"):
            msg = say(m.chat.id, "3/6 : entrez le mot de passe (4-64 car., sans espace ni ':') :")
            bot.register_next_step_handler(msg, on_password)
        elif proto == "Trojan":
            # type a password OR tap the generate button
            msg = say(m.chat.id, "3/6 : mot de passe — tapez-le, ou cliquez Générer :",
                      [[("🎲 Générer automatiquement", "create:genpass")], BACK_HOME[0]])
            bot.register_next_step_handler(msg, on_password)
        else:
            after_secret(m, s["data"])

    def on_password(m):
        s = get_session(m)
        if not s or s["step"] != "create_password":
            return show_home(m.chat.id, m.from_user.id)
        s["data"]["password"] = (m.text or "").strip()
        set_session(m, "create_ctype" if s["data"]["proto"] == "SSH" else "create_days", s["data"])
        if s["data"]["proto"] == "SSH":
            say(m.chat.id, "4/6 : type de connexion SSH :",
                [[("all", "create:ctype:all"), ("direct (22)", "create:ctype:direct"),
                  ("payload (80)", "create:ctype:payload"), ("ws-tls (443)", "create:ctype:ws-tls")]])
        else:
            ask_days(m, s["data"])

    def on_genpass(cq):
        s = get_session(cq.message)
        if not s:
            return edit(cq, "Session expirée.", BACK_HOME)
        s["data"]["password"] = None  # backend generates it
        set_session(cq.message, "create_days", s["data"])
        ask_days(cq.message, s["data"], edit_cq=cq)

    def after_secret(m, data, edit_cq=None):
        # SSH connection type or straight to duration
        if data["proto"] == "SSH" and "connection_type" not in data:
            set_session(m, "create_ctype", data)
            return say(m.chat.id, "Type de connexion SSH :",
                       [[("all", "create:ctype:all"), ("direct (22)", "create:ctype:direct"),
                         ("payload (80)", "create:ctype:payload"), ("ws-tls (443)", "create:ctype:ws-tls")]])
        ask_days(m, data, edit_cq=edit_cq)

    def pick_ctype(cq, ctype):
        s = get_session(cq.message)
        if not s:
            return edit(cq, "Session expirée.", BACK_HOME)
        s["data"]["connection_type"] = ctype
        set_session(cq.message, "create_days", s["data"])
        ask_days(cq.message, s["data"], edit_cq=cq)

    def ask_days(m, data, edit_cq=None):
        set_session(m, "create_days", data)
        text = "5/6 : durée (7 à 30 jours) :"
        rows = [[("7 jours", "create:days:7"), ("14 jours", "create:days:14"), ("30 jours", "create:days:30")],
                [("✏️ Autre durée", "create:days:custom")], [("◀️ Annuler", "menu:protocols")]]
        if edit_cq is not None:
            edit(edit_cq, text, rows)
        else:
            say(m.chat.id, text, rows)

    def pick_days(cq, days):
        s = get_session(cq.message)
        if not s:
            return edit(cq, "Session expirée.", BACK_HOME)
        if days == "custom":
            set_session(cq.message, "create_days_custom", s["data"])
            msg = say(cq.message.chat.id, "Entrez la durée en jours (7 à 30) :")
            return bot.register_next_step_handler(msg, on_days_custom)
        s["data"]["days"] = int(days)
        set_session(cq.message, "create_quota", s["data"])
        ask_quota(cq.message, s["data"], edit_cq=cq)

    def on_days_custom(m):
        s = get_session(m)
        if not s or s["step"] != "create_days_custom":
            return show_home(m.chat.id, m.from_user.id)
        try:
            days = int((m.text or "").strip())
        except ValueError:
            return say(m.chat.id, "Nombre invalide — durée entre 7 et 30 jours.", BACK_HOME)
        if not 7 <= days <= 30:
            return say(m.chat.id, "⛔ Durée impossible : minimum 7 jours, maximum 30 jours "
                                  "(même règle que le panel et le terminal).", BACK_HOME)
        s["data"]["days"] = days
        set_session(m, "create_quota", s["data"])
        ask_quota(m, s["data"])

    def ask_quota(m, data, edit_cq=None):
        set_session(m, "create_quota", data)
        text = "6/6 : quota en Go (0 = aucun quota) :"
        rows = [[("10 Go", "create:quota:10"), ("50 Go", "create:quota:50"), ("100 Go", "create:quota:100")],
                [("✏️ Autre quota", "create:quota:custom")], [("◀️ Annuler", "menu:protocols")]]
        if edit_cq is not None:
            edit(edit_cq, text, rows)
        else:
            say(m.chat.id, text, rows)

    def pick_quota(cq, quota):
        s = get_session(cq.message)
        if not s:
            return edit(cq, "Session expirée.", BACK_HOME)
        if quota == "custom":
            set_session(cq.message, "create_quota_custom", s["data"])
            msg = say(cq.message.chat.id, "Entrez le quota en Go :")
            return bot.register_next_step_handler(msg, on_quota_custom)
        s["data"]["quota_gb"] = int(quota)
        set_session(cq.message, "create_confirm", s["data"])
        show_recap(cq.message, s["data"], edit_cq=cq)

    def on_quota_custom(m):
        s = get_session(m)
        if not s or s["step"] != "create_quota_custom":
            return show_home(m.chat.id, m.from_user.id)
        try:
            quota = int((m.text or "").strip())
        except ValueError:
            return say(m.chat.id, "Nombre invalide.", BACK_HOME)
        if quota < 0:
            return say(m.chat.id, "⛔ Quota négatif impossible.", BACK_HOME)
        s["data"]["quota_gb"] = quota
        set_session(m, "create_confirm", s["data"])
        show_recap(m, s["data"])

    def show_recap(m, data, edit_cq=None):
        lines = [f"Récapitulatif — {data['proto']}",
                 f"Configuration : {data['config_name']}",
                 f"Utilisateur : {data['username']}"]
        if data.get("password"):
            lines.append(f"Mot de passe : {data['password']}")
        elif data["proto"] == "Trojan":
            lines.append("Mot de passe : généré automatiquement")
        if data.get("connection_type"):
            lines.append(f"Connexion SSH : {data['connection_type']}")
        lines.append(f"Durée : {data['days']} jours")
        lines.append(f"Quota : {data['quota_gb']} Go")
        if data["proto"] in ("VLESS", "VMess", "Trojan"):
            lines.append("Le PATH de la configuration sera utilisé automatiquement.")
        rows = [[("✅ Confirmer la création", "create:confirm")],
                [("◀️ Annuler", "menu:protocols")]]
        if edit_cq is not None:
            edit(edit_cq, "\n".join(lines), rows)
        else:
            say(m.chat.id, "\n".join(lines), rows)

    def do_create(cq):
        s = get_session(cq.message)
        if not s:
            return edit(cq, "Session expirée — recommencez.", BACK_HOME)
        data = dict(s["data"])
        params = {"username": data["username"], "config_id": data["config_id"],
                  "days": data["days"], "quota_gb": data["quota_gb"]}
        for k in ("password", "connection_type"):
            if data.get(k):
                params[k] = data[k]
        tr = data.get("transport")
        if tr in ("ws", "grpc", "xhttp"):
            params["transport"] = tr
        # path is intentionally NOT sent: the backend uses the configuration's
        # own PATH automatically (§1) — one PATH per configuration
        answer(cq, "Création en cours…")
        r = call("create_client", cq.from_user.id, params)
        clear_session(cq.message)
        if not r["ok"]:
            return edit(cq, f"⛔ {r['error']}", BACK_HOME)
        c = r["data"]["created"]
        text = f"✅ Identifiant créé : {c['username']}\nExpire : {fmt_date(c.get('expires_at'))}"
        if c.get("uri"):
            text += f"\n\nLien d'import :\n{c['uri']}"
        edit(cq, text, [[("👥 Voir mes clients", "menu:clients")]] + BACK_HOME[1:])

    # ── clients list (paginated) + detail + actions ─────────────────────────
    def show_clients(cq, proto="", page=1):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("clients", cq.from_user.id, {"page": page, "per": 8, "protocol": proto})
        if not r["ok"]:
            return need_auth(cq, r)
        d = r["data"]
        items = d["items"]
        if not items:
            return edit(cq, "Aucun client pour le moment.", BACK_HOME)
        lines = [f"👥 Clients ({d['total']}) — page {d['page']}"]
        rows = []
        for c in items:
            lines.append(f"• {c['username']} — {c['protocol']} — {c['status']} — exp {fmt_date(c['expires_at'])}")
            rows.append([(c["username"], f"c:{c['id']}")])
        nav = []
        if d["page"] > 1:
            nav.append(("◀️", f"clients:page:{proto}:{d['page']-1}" if proto else f"clients:page::{d['page']-1}"))
        nav.append(("⟳", f"clients:page:{proto}:{d['page']}" if proto else f"clients:page::{d['page']}"))
        if d["page"] * d["per"] < d["total"]:
            nav.append(("▶️", f"clients:page:{proto}:{d['page']+1}" if proto else f"clients:page::{d['page']+1}"))
        if nav:
            rows.append(nav)
        rows += BACK_HOME
        edit(cq, "\n".join(lines), rows)

    def show_client(cq, cid):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("client_detail", cq.from_user.id, {"username": cid})
        if not r["ok"]:
            return need_auth(cq, r)
        c = r["data"]
        text = (f"👤 {c['username']}\n"
                f"Protocole : {c['protocol']} · Configuration : {c['config']}\n"
                f"Statut : {c['status']}\n"
                f"Quota : {fmt_bytes(c['used_bytes'])} utilisés / {fmt_bytes(c['quota_bytes'])}\n"
                f"Restant : {fmt_bytes(c['remaining_bytes'])}\n"
                f"Expiration : {fmt_date(c['expires_at'])}")
        rows = []
        if c["status"] == "suspended":
            rows.append([("▶️ Réactiver", f"c:{cid}:resume")])
        else:
            rows.append([("⏸ Suspendre", f"c:{cid}:suspend")])
        rows.append([("🔁 Renouveler", f"c:{cid}:renew")])
        rows.append([("📦 Ajuster le quota", f"c:{cid}:quota")])
        rows.append([("🗑 Supprimer", f"c:{cid}:del")])
        rows += BACK_HOME
        edit(cq, text, rows)

    def client_action(cq, cid, action):
        answer(cq, "Opération en cours…")
        r = call(action, cq.from_user.id, {"username": cid})
        if not r["ok"]:
            return edit(cq, f"⛔ {r['error']}", BACK_HOME)
        if action == "delete_client":
            ref = r["data"].get("refunded_bytes", 0)
            note = f" — restitué {fmt_bytes(ref)} (non consommé)" if ref else ""
            return edit(cq, f"✅ Identifiant supprimé{note}.", BACK_HOME)
        show_client(cq, cid)

    def ask_renew(cq, cid):
        edit(cq, "Renouvellement — maximum 30 jours par opération :",
             [[("7 jours", f"c:{cid}:renew:7"), ("14 jours", f"c:{cid}:renew:14"),
               ("30 jours", f"c:{cid}:renew:30")], BACK_HOME[0]])

    def do_renew(cq, cid, days):
        answer(cq, "Renouvellement…")
        r = call("renew_client", cq.from_user.id, {"username": cid, "days": int(days)})
        if not r["ok"]:
            return edit(cq, f"⛔ {r['error']}", BACK_HOME)
        edit(cq, f"✅ Renouvelé {days} jours — expiration : {fmt_date(r['data'].get('expires_at'))}",
             BACK_HOME)

    def ask_quota_edit(cq, cid):
        set_session(cq.message, "client_quota", {"cid": cid})
        msg = say(cq.message.chat.id, "Nouveau quota en Go (0 = aucun quota) :")
        bot.register_next_step_handler(msg, on_client_quota)

    def on_client_quota(m):
        s = get_session(m)
        if not s or s["step"] != "client_quota":
            return show_home(m.chat.id, m.from_user.id)
        try:
            quota = int((m.text or "").strip())
        except ValueError:
            return say(m.chat.id, "Nombre invalide.", BACK_HOME)
        r = call("quota_client", m.from_user.id, {"username": s["data"]["cid"], "quota_gb": quota})
        if not r["ok"]:
            return say(m.chat.id, f"⛔ {r['error']}", BACK_HOME)
        say(m.chat.id, f"✅ Quota mis à jour : {quota} Go", BACK_HOME)

    # ── visible panel accounts ──────────────────────────────────────────────
    def show_users(cq):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("users", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        items = r["data"]["items"]
        if not items:
            return edit(cq, "Aucun compte visible.", BACK_HOME)
        text = "🏢 Comptes visibles :\n" + "\n".join(
            f"• {u['username']} — {u['role']} ({u['status']})" for u in items)
        edit(cq, text, BACK_HOME)

    def show_stats(cq):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("stats", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        d = r["data"]
        edit(cq, f"📊 Statistiques réelles\nClients : {d['clients']}\n"
                 f"Trafic mesuré : {fmt_bytes(d['used_bytes_total'])}\n"
                 f"Quota alloué : {fmt_bytes(d['quota_bytes_total'])}", BACK_HOME)

    # ── account creation from the bot (same backend route as the panel) ─────
    def start_create_account(cq):
        r = call("summary", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        roles = (r["data"].get("permissions") or {}).get("creatable_roles") or []
        if not roles:
            return edit(cq, "Vous n'êtes pas autorisé à créer des comptes.", BACK_HOME)
        set_session(cq.message, "acc_role", {})
        edit(cq, "➕ Créer un compte — choisissez le rôle :",
             [[(r_, f"acc:role:{r_}")] for r_ in roles] + BACK_HOME)

    def pick_acc_role(cq, role):
        set_session(cq.message, "acc_username", {"role": role})
        msg = say(cq.message.chat.id, f"Rôle : {role}\nEntrez le nom du compte (ex. revendeur@exemple.com) :")
        bot.register_next_step_handler(msg, on_acc_username)

    def on_acc_username(m):
        s = get_session(m)
        if not s or s["step"] != "acc_username":
            return show_home(m.chat.id, m.from_user.id)
        s["data"]["username"] = (m.text or "").strip()
        set_session(m, "acc_password", s["data"])
        msg = say(m.chat.id, "Entrez un mot de passe (6-256 caractères) :")
        bot.register_next_step_handler(msg, on_acc_password)

    def on_acc_password(m):
        s = get_session(m)
        if not s or s["step"] != "acc_password":
            return show_home(m.chat.id, m.from_user.id)
        s["data"]["password"] = m.text or ""
        set_session(m, "acc_quota", s["data"])
        msg = say(m.chat.id, "Quota en Go pour ce compte (0 = limité à zéro) :")
        bot.register_next_step_handler(msg, on_acc_quota)

    def on_acc_quota(m):
        s = get_session(m)
        if not s or s["step"] != "acc_quota":
            return show_home(m.chat.id, m.from_user.id)
        try:
            quota = int((m.text or "").strip())
        except ValueError:
            return say(m.chat.id, "Nombre invalide.", BACK_HOME)
        data = dict(s["data"])
        data["quota_gb"] = quota
        data["days"] = 30
        r = call("create_account", m.from_user.id, data)
        clear_session(m)
        if not r["ok"]:
            return say(m.chat.id, f"⛔ {r['error']}", BACK_HOME)
        c = r["data"]["created"]
        say(m.chat.id, f"✅ Compte créé : {c['username']} ({c['role']})\n"
                       "Attribuez-lui des configurations depuis le panel si nécessaire.", BACK_HOME)

    # ── §2.1 access requests ────────────────────────────────────────────────
    def ask_access(cq):
        set_session(cq.message, "access_message", {})
        msg = say(cq.message.chat.id,
                  "📨 Décrivez votre demande en quelques mots (votre besoin, votre projet…).\n"
                  "Elle sera transmise au super administrateur. /cancel pour annuler.")
        bot.register_next_step_handler(msg, on_access_message)

    def on_access_message(m):
        s = get_session(m)
        if not s or s["step"] != "access_message":
            return show_home(m.chat.id, m.from_user.id)
        message = (m.text or "").strip()
        if not message:
            return say(m.chat.id, "Message vide — recommencez depuis le menu.", BACK_HOME)
        r = call("request_access", m.from_user.id,
                 {"message": message, "username": m.from_user.username or ""})
        clear_session(m)
        if not r["ok"]:
            return say(m.chat.id, f"⛔ {r['error']}", BACK_HOME)
        d = r["data"]
        for tg in d.get("notify") or []:
            try:
                bot.send_message(tg, f"📨 Nouvelle demande d'accès\n"
                                     f"Telegram id : {m.from_user.id}\n"
                                     f"@{(m.from_user.username or '—')}\n\n{message}",
                                 reply_markup=_kb([[("📋 Voir la demande", f"req:{d['request_id']}")]]))
            except Exception:
                pass  # admin may have blocked the bot — the request stays pending
        say(m.chat.id, "✅ Demande envoyée au super administrateur. "
                       "Vous recevrez une notification dès qu'elle sera traitée.", BACK_HOME)

    def access_status(cq):
        r = call("access_status", cq.from_user.id)
        if not r["ok"]:
            return edit(cq, f"⛔ {r['error']}", BACK_HOME)
        st = r["data"].get("status")
        fr = {"none": "Vous n'avez pas de demande en cours.",
              "pending": "⏳ Votre demande est en attente de traitement.",
              "accepted": "✅ Votre demande a été acceptée — /start pour utiliser le bot.",
              "refused": "❌ Votre demande a été refusée."}.get(st, str(st))
        edit(cq, fr, BACK_HOME)

    def show_bot_users(cq):
        clear_session(cq.message)
        r = call("bot_users", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        items = r["data"]["items"]
        if not items:
            return edit(cq, "👥 Aucun utilisateur n\u2019a encore démarré le bot.", BACK_HOME)
        lines = [f"👥 Utilisateurs du bot ({len(items)}) :"]
        for u in items[:30]:
            lines.append(f"• {u['first_name'] or u['username'] or '—'} (@{u['username'] or '—'})\n"
                         f"   ID {u['tg_id']} — {'autorisé' if u['authorized'] else 'non autorisé'}"
                         + (f" — compte {u['account']}" if u.get("account") else "")
                         + f" — dès le {fmt_date(u['first_seen_at'])}")
        edit(cq, "\n".join(lines), BACK_HOME)

    def show_access_requests(cq):
        clear_session(cq.message)  # leaving a flow cancels its pending input step
        r = call("access_requests", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        items = r["data"]["items"]
        if not items:
            return edit(cq, "📨 Aucune demande d'accès en attente.", BACK_HOME)
        rows = [[(f" Demande #{i+1} — tg {it['tg_id']}", f"req:{it['id']}")] for i, it in enumerate(items)]
        edit(cq, f"📨 {len(items)} demande(s) d'accès en attente :", rows + BACK_HOME)

    def show_request(cq, rid):
        r = call("access_requests", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        it = next((x for x in r["data"]["items"] if x["id"] == rid), None)
        if not it:
            return edit(cq, "Demande introuvable ou déjà traitée.", BACK_HOME)
        text = (f"📨 Demande d'accès\nTelegram id : {it['tg_id']}  @{it['tg_username'] or '—'}\n"
                f"Reçue : {fmt_date(it['created_at'])}\n\nMessage :\n{it['message']}")
        edit(cq, text, [[("✅ Accepter", f"req:{rid}:accept"), ("❌ Refuser", f"req:{rid}:refuse")]] + BACK_HOME)

    def accept_request(cq, rid):
        r = call("access_accounts", cq.from_user.id)
        if not r["ok"]:
            return need_auth(cq, r)
        accounts = r["data"]["items"]
        if not accounts:
            return edit(cq, "Aucun compte panel disponible pour lier cet utilisateur.", BACK_HOME)
        set_session(cq.message, "grant_account", {"rid": rid, "accounts": accounts})
        rows = [[(f"{a['username']} ({a['role']})", f"grant:{i}")] for i, a in enumerate(accounts)]
        edit(cq, "Accepter la demande — liez-la à quel compte panel ?\n"
                 "L'utilisateur agira avec les permissions de CE compte.", rows + BACK_HOME)

    def grant_account(cq, idx):
        s = get_session(cq.message)
        if not s or s["step"] != "grant_account":
            return edit(cq, "Session expirée.", BACK_HOME)
        try:
            account = s["data"]["accounts"][int(idx)]
        except (ValueError, IndexError):
            return edit(cq, "Choix invalide.", BACK_HOME)
        rid = s["data"]["rid"]
        r = call("access_decide", cq.from_user.id,
                 {"request_id": rid, "decision": "accept", "user_id": account["id"]})
        clear_session(cq.message)
        if not r["ok"]:
            return edit(cq, f"⛔ {r['error']}", BACK_HOME)
        notify_requester(r["data"].get("tg_id"), "accepted", account["username"])
        edit(cq, f"✅ Demande acceptée — l'utilisateur est lié au compte {account['username']}.", BACK_HOME)

    def refuse_request(cq, rid):
        edit(cq, "Confirmer le refus de cette demande ?",
             [[("❌ Oui, refuser", f"req:{rid}:refuse:yes"), ("◀️ Retour", f"req:{rid}")]])

    def do_refuse(cq, rid):
        r = call("access_decide", cq.from_user.id, {"request_id": rid, "decision": "refuse"})
        if not r["ok"]:
            return edit(cq, f"⛔ {r['error']}", BACK_HOME)
        notify_requester(r["data"].get("tg_id"), "refused")
        edit(cq, "❌ Demande refusée. L'utilisateur en a été informé.", BACK_HOME)

    def notify_requester(tg_id, status, account=""):
        if not tg_id:
            return
        text = ("✅ Votre demande a été acceptée. Vous pouvez maintenant utiliser le bot "
                f"(lien : {account}). Envoyez /start." if status == "accepted"
                else "❌ Votre demande d'accès a été refusée par l'administrateur.")
        try:
            bot.send_message(tg_id, text)
        except Exception:
            pass

    # ── commands (shortcuts — buttons are the primary navigation) ───────────
    @bot.message_handler(commands=["start", "help"])
    def cmd_start(m):
        clear_session(m)
        # §8.2 — record the FIRST start (once per user, backend-idempotent)
        # and notify the super admins a single time with the user's identity.
        r = call("register_start", m.from_user.id,
                 {"username": m.from_user.username or "", "first_name": m.from_user.first_name or ""})
        if r["ok"] and r["data"].get("is_new"):
            u = r["data"]["user"]
            seen = u.get("first_seen_at") or ""
            text = ("🆕 Nouvel utilisateur a démarré le bot\n\n"
                    f"Nom : {u.get('first_name') or '—'}\n"
                    f"Username : @{u.get('username') or '—'}\n"
                    f"Telegram ID : {u.get('tg_id')}\n"
                    f"Premier démarrage : {fmt_date(seen)} {seen[11:19]}\n"
                    f"Autorisé : {'oui' if r['data'].get('authorized') else 'non'}")
            for tg in r["data"].get("notify") or []:
                try:
                    bot.send_message(tg, text, reply_markup=_kb(
                        [[("👥 Utilisateurs du bot", "menu:bot_users")]]))
                except Exception:
                    pass  # admin blocked the bot: the user row still exists
        show_home(m.chat.id, m.from_user.id)

    @bot.message_handler(commands=["myid"])
    def cmd_myid(m):
        bot.reply_to(m, f"Votre identifiant Telegram : {m.from_user.id}")

    @bot.message_handler(commands=["cancel"])
    def cmd_cancel(m):
        clear_session(m)
        bot.reply_to(m, "Opération annulée.", reply_markup=_kb(BACK_HOME))

    # ── callback router (all buttons) ───────────────────────────────────────
    @bot.callback_query_handler(func=lambda c: True)
    def on_callback(cq):
        data = cq.data or ""
        answer(cq)
        if data == "noop":
            return
        if data == "menu:home":
            clear_session(cq.message)
            return show_home(cq.message.chat.id, cq.from_user.id, edit_cq=cq)
        if data == "menu:back":
            return show_home(cq.message.chat.id, cq.from_user.id, edit_cq=cq)
        if data == "menu:protocols":
            return show_protocols(cq)
        if data.startswith("proto:"):
            return show_protocol(cq, data.split(":", 1)[1])
        if data.startswith("create:start:"):
            return start_create(cq, data.split(":", 2)[2])
        if data.startswith("create:cfg:"):
            return create_pick_config(cq, data.split(":", 2)[2])
        if data.startswith("create:ctype:"):
            return pick_ctype(cq, data.split(":", 2)[2])
        if data == "create:genpass":
            return on_genpass(cq)
        if data.startswith("create:days:"):
            return pick_days(cq, data.split(":", 2)[2])
        if data.startswith("create:quota:"):
            return pick_quota(cq, data.split(":", 2)[2])
        if data == "create:confirm":
            return do_create(cq)
        if data.startswith("clients:"):
            parts = data.split(":")
            # clients:page:<proto>:<page>  |  clients:proto:<proto>:<page>
            if parts[1] == "page":
                proto = parts[2] if len(parts) > 3 and parts[2] else ""
                page = int(parts[3] if len(parts) > 3 and parts[3].isdigit() else (parts[2] if len(parts) > 2 and parts[2].isdigit() else 1))
                return show_clients(cq, proto, page)
            if parts[1] == "proto":
                return show_clients(cq, parts[2], int(parts[3]) if len(parts) > 3 else 1)
        if data == "menu:clients":
            return show_clients(cq)
        if data.startswith("c:"):
            parts = data.split(":")
            cid = parts[1]
            action = parts[2] if len(parts) > 2 else ""
            if not action:
                return show_client(cq, cid)
            if action == "suspend":
                return client_action(cq, cid, "suspend_client")
            if action == "resume":
                return client_action(cq, cid, "resume_client")
            if action == "renew":
                return ask_renew(cq, cid) if len(parts) == 3 else do_renew(cq, cid, parts[3])
            if action == "quota":
                return ask_quota_edit(cq, cid)
            if action == "del":
                if len(parts) > 3 and parts[3] == "yes":
                    return client_action(cq, cid, "delete_client")
                return edit(cq, "⚠️ Suppression définitive — l'identifiant sera retiré du service.\n"
                                "Confirmez-vous ?",
                            [[("🗑 Oui, supprimer", f"c:{cid}:del:yes")], BACK_HOME[0]])
        if data == "menu:users":
            return show_users(cq)
        if data == "menu:stats":
            return show_stats(cq)
        if data == "acct:show":
            return show_account(cq)
        if data == "menu:create_account":
            return start_create_account(cq)
        if data.startswith("acc:role:"):
            return pick_acc_role(cq, data.split(":", 2)[2])
        if data == "menu:access_requests":
            return show_access_requests(cq)
        if data == "menu:bot_users":
            return show_bot_users(cq)
        if data == "access:ask":
            return ask_access(cq)
        if data == "access:status":
            return access_status(cq)
        if data.startswith("req:"):
            parts = data.split(":")
            rid = parts[1]
            action = parts[2] if len(parts) > 2 else ""
            if not action:
                return show_request(cq, rid)
            if action == "accept":
                return accept_request(cq, rid)
            if action == "refuse" and len(parts) == 3:
                return refuse_request(cq, rid)
            if action == "refuse" and len(parts) > 3 and parts[3] == "yes":
                return do_refuse(cq, rid)
        if data.startswith("grant:"):
            return grant_account(cq, data.split(":", 1)[1])
        edit(cq, "Action inconnue — retour au menu.", BACK_HOME)

    # text messages outside an explicit step → gentle reminder, no commands needed
    @bot.message_handler(func=lambda m: True)
    def fallback(m):
        s = get_session(m)
        if s:
            # a navigation session is open: use the buttons (or /cancel)
            return bot.reply_to(m, "Utilisez les boutons à l'écran, ou /cancel pour annuler.")
        show_home(m.chat.id, m.from_user.id)

    print("CONTINENT TUNNEL bot started — inline buttons, backend-enforced rules.", flush=True)
    bot.infinity_polling()


if __name__ == "__main__":
    main()
