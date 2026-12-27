#!/usr/bin/env python3
"""CONTINENT TUNNEL - Bot Telegram d'administration.

Utilise exactement le meme backend (continent_core) que le panel web et le
terminal. Toutes les verifications de droits sont faites cote serveur.
"""
import html
import json
import logging
import os
import sys
import threading
from datetime import datetime

import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(BASE_DIR, "modules"), os.path.join(BASE_DIR, "lib"),
           "/opt/continent/lib", os.environ.get("CONTINENT_LIB", "")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import continent_core as core
import store

logging.basicConfig(level=logging.WARNING, format="%(asctime)s %(levelname)s %(message)s")
CONFIG_FILE = os.path.join(store.BOT_DIR, "config.json")


def load_config():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


config = load_config()
if not config and os.environ.get("CONTINENT_BOT_TEST", "0") != "1":
    sys.stderr.write("Configuration bot introuvable: %s\n" % CONFIG_FILE)
    sys.exit(1)
config = config or {"bot_token": "test", "super_admin": 0}

bot = telebot.TeleBot(config.get("bot_token") or "test")
SUPER_ADMIN = int(config.get("super_admin") or 0)
BRAND = config.get("brand", "🜲 CONTINENT TUNNEL")
if SUPER_ADMIN and not store.get_setting("super_admin"):
    store.set_setting("super_admin", str(SUPER_ADMIN))

PROTO_LABELS = {
    "ssh": "SSH / WS", "zivpn": "ZIVPN", "udp": "UDP Custom", "vless": "VLESS",
    "vmess": "VMess", "trojan": "Trojan", "shadowsocks": "Shadowsocks",
    "socks": "SOCKS", "http": "HTTP Proxy", "wireguard": "WireGuard",
    "hysteria": "Hysteria 2", "masque": "MASQUE",
}
PROTO_ORDER = ["ssh", "vless", "vmess", "trojan", "shadowsocks", "socks", "http",
               "wireguard", "hysteria", "masque", "zivpn", "udp"]
XRAY_PROTOS = set(store.XRAY_PROTOS)
SYS_PROTOS = set(store.SYS_PROTOS)
pending = {}        # etat des saisies en cours par utilisateur
send_state = {}     # conversation ouverte en cours d'envoi (admin)


def esc(t):
    return html.escape(str(t if t is not None else ""))


def kb(rows):
    m = InlineKeyboardMarkup()
    for row in rows:
        if isinstance(row, InlineKeyboardButton):
            m.add(row)
        else:
            m.add(*row)
    return m


def btn(text, data):
    return InlineKeyboardButton(text, callback_data=data)


def actor_of(uid):
    return core.tg_role(uid)


def license_gate(chat_id=None, call=None):
    """Garde-fou licence : suspend les actions du bot si la licence n'est pas valide."""
    try:
        import license_core
        ok, res = license_core.guard()
    except Exception as exc:
        ok, res = False, {"valid": False, "status": "unverified", "message": str(exc)}
    if ok:
        return True
    text = ("🔒 <b>Licence %s</b>\n\n%s\n\nExpiration : %s\nClé : %s\n\n"
            "Les fonctionnalités protégées sont suspendues. Contactez le propriétaire "
            "pour prolonger la licence." % (
                esc(res.get("status", "invalide")), esc(res.get("message", "")),
                esc(res.get("expires") or "-"), esc(res.get("key") or "-")))
    if call is not None:
        try:
            bot.answer_callback_query(call.id, "Licence invalide ou expiree")
        except Exception:
            pass
        try:
            show(call, text, markup=kb([[back_home_btn()]]))
        except Exception:
            pass
    elif chat_id:
        try:
            bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=kb([[back_home_btn()]]))
        except Exception:
            pass
    return False

def back_home_btn():
    return btn("🏠 Menu principal", "home")


def show(call, text, markup=None):
    """Edite le message (ou en renvoie un nouveau si c'est une photo)."""
    try:
        if call.message.content_type == "photo":
            try:
                bot.delete_message(call.message.chat.id, call.message.message_id)
            except Exception:
                pass
            bot.send_message(call.message.chat.id, text, parse_mode="HTML", reply_markup=markup)
        else:
            bot.edit_message_text(text, chat_id=call.message.chat.id,
                                  message_id=call.message.message_id,
                                  parse_mode="HTML", reply_markup=markup)
    except Exception:
        bot.send_message(call.message.chat.id, text, parse_mode="HTML", reply_markup=markup)


# ---------------------------------------------------------------------------
# Enregistrement persistant des utilisateurs Telegram
# ---------------------------------------------------------------------------

def register_tg_user(from_user):
    row, is_new = core.tg_touch(from_user)
    if is_new and not row.get("notified"):
        if core.tg_mark_notified(from_user.id):
            try:
                markup = kb([[btn("💬 Ouvrir la messagerie", "msg")]])
                bot.send_message(
                    SUPER_ADMIN,
                    "🆕 <b>Nouvel utilisateur sur %s</b>\n\n"
                    "👤 Nom : %s\n🔗 Username : %s\n🆔 ID : <code>%s</code>\n📅 Première visite : %s"
                    % (esc(BRAND), esc(from_user.first_name or "N/A"),
                       esc(("@" + from_user.username) if from_user.username else "N/A"),
                       from_user.id, esc(row["first_seen"])),
                    parse_mode="HTML", reply_markup=markup)
            except Exception:
                pass
    return row


def notify_admins(text, markup=None):
    for uid in admin_ids():
        try:
            bot.send_message(uid, text, parse_mode="HTML", reply_markup=markup)
        except Exception:
            pass


def admin_ids():
    ids = set()
    if SUPER_ADMIN:
        ids.add(SUPER_ADMIN)
    for u in store.list_users():
        if u["role"] in ("owner", "admin") and not str(u.get("pw", "")).startswith("!"):
            pass
    for row in store.query("SELECT tg_id, panel_user FROM tg_users WHERE authorized=1"):
        role = core.tg_role(row["tg_id"])
        if role and role["role"] in ("owner", "admin"):
            ids.add(row["tg_id"])
    return ids


# ---------------------------------------------------------------------------
# Menus
# ---------------------------------------------------------------------------

def main_menu(uid):
    actor = actor_of(uid)
    rows = []
    protos = [p for p in PROTO_ORDER if p in PROTO_LABELS]
    for i in range(0, len(protos), 2):
        chunk = protos[i:i + 2]
        rows.append([btn(PROTO_LABELS[p], "p:" + p) for p in chunk])
    role = actor["role"] if actor else None
    rows.append([btn("📊 Statistiques", "stats"), btn("👤 Mon profil", "profile")])
    if role in ("owner", "admin"):
        rows.append([btn("💬 Messagerie", "msg"), btn("📥 Demandes d'accès", "reqs")])
        rows.append([btn("🧾 Journal", "audit")])
    if role == "owner":
        rows.append([btn("👥 Utilisateurs & rôles", "admins")])
    rows.append([btn("🏠 Menu principal", "home")])
    return kb(rows)


def home_text(uid):
    actor = actor_of(uid)
    if not actor:
        return None
    q = store.quota_summary(actor["username"]) if actor.get("username") else None
    extra = ""
    if q and not q.get("unlimited"):
        extra = "\n💳 Quota restant : <b>%s j</b> | Comptes : <b>%s/%s</b>" % (
            q["remaining_days"], q["accounts_active"], q["accounts_limit"])
    return ("<b>🜲 CONTINENT TUNNEL 🜲</b>\n"
            "Connecté : %s (%s)%s\n\nChoisissez un protocole ou une action :"
            % (esc(actor["username"]), esc(actor["role"]), extra))


def send_home(chat_id, uid):
    actor = actor_of(uid)
    if not actor:
        return send_unauthorized(chat_id, uid)
    bot.send_message(chat_id, home_text(uid), parse_mode="HTML", reply_markup=main_menu(uid))


def unauthorized_view(uid):
    text = ("⛔ <b>Accès restreint — %s</b>\n\n"
            "Vous n'êtes pas encore autorisé à utiliser ce bot.\n"
            "Vous pouvez demander un accès ou contacter le propriétaire."
            % esc(BRAND))
    markup = kb([[btn("📝 Demander un accès", "ask_access"),
                  btn("📩 Contacter le propriétaire", "contact_owner")]])
    return text, markup


def send_unauthorized(chat_id, uid):
    text, markup = unauthorized_view(uid)
    bot.send_message(chat_id, text, parse_mode="HTML", reply_markup=markup)


# ---------------------------------------------------------------------------
# /start et commandes
# ---------------------------------------------------------------------------

@bot.message_handler(commands=["start"])
def cmd_start(message):
    if not license_gate(message.chat.id):
        return
    register_tg_user(message.from_user)
    pending.pop(message.from_user.id, None)
    send_state.pop(message.from_user.id, None)
    actor = actor_of(message.from_user.id)
    if not actor:
        send_unauthorized(message.chat.id, message.from_user.id)
        return
    send_home(message.chat.id, message.from_user.id)


@bot.message_handler(commands=["menu"])
def cmd_menu(message):
    return
    cmd_start(message)


@bot.message_handler(commands=["setbrand"])
def cmd_setbrand(message):
    if not license_gate(message.chat.id):
        return
    if message.from_user.id != SUPER_ADMIN:
        return
    args = message.text.split(None, 1)
    if len(args) < 2:
        bot.reply_to(message, "Usage : /setbrand <nom>")
        return
    cfg = load_config()
    cfg["brand"] = args[1].strip()
    os.makedirs(os.path.dirname(CONFIG_FILE) or ".", exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    global BRAND
    BRAND = cfg["brand"]
    bot.reply_to(message, "✅ Marque mise à jour : <b>%s</b>" % esc(BRAND), parse_mode="HTML")


# ---------------------------------------------------------------------------
# Callbacks : navigation de base
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda c: c.data == "home")
def cb_home(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    register_tg_user(call.from_user)
    actor = actor_of(call.from_user.id)
    if not actor:
        text, markup = unauthorized_view(call.from_user.id)
        show(call, text, markup)
        return
    try:
        bot.delete_message(call.message.chat.id, call.message.message_id)
    except Exception:
        pass
    bot.send_message(call.message.chat.id, home_text(call.from_user.id),
                     parse_mode="HTML", reply_markup=main_menu(call.from_user.id))


@bot.callback_query_handler(func=lambda c: c.data == "cancel")
def cb_cancel(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    pending.pop(call.from_user.id, None)
    send_state.pop(call.from_user.id, None)
    actor = actor_of(call.from_user.id)
    if not actor:
        text, markup = unauthorized_view(call.from_user.id)
        show(call, text, markup)
        return
    show(call, home_text(call.from_user.id), main_menu(call.from_user.id))


@bot.callback_query_handler(func=lambda c: c.data == "profile")
def cb_profile(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    q = store.quota_summary(actor["username"]) or {}
    u = store.get_user(actor["username"]) or {}
    if q.get("unlimited"):
        text = ("👤 <b>Mon profil</b>\n\nNom : <code>%s</code>\nRôle : <b>%s</b>\n"
                "Quota : illimité\nExpiration : %s"
                % (esc(actor["username"]), esc(actor["role"]),
                   esc(u.get("expires_at") or "illimitée")))
    else:
        text = ("👤 <b>Mon profil</b>\n\nNom : <code>%s</code>\nRôle : <b>%s</b>\n"
                "💳 Quota reçu : %s j\n📤 Distribué : %s j\n✅ Restant : %s j\n"
                "👥 Comptes actifs : %s / %s\n⏳ Durée max par compte : %s j\n"
                "📅 Expiration : %s"
                % (esc(actor["username"]), esc(actor["role"]), q.get("received_days"),
                   q.get("allocated_days"), q.get("remaining_days"),
                   q.get("accounts_active"), q.get("accounts_limit"),
                   q.get("max_days"), esc(u.get("expires_at") or "aucune")))
    show(call, text, kb([[back_home_btn()]]))


@bot.callback_query_handler(func=lambda c: c.data == "stats")
def cb_stats(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    ok, d = core.dashboard(actor)
    lines = ["📊 <b>Statistiques</b>", ""]
    acc = d["accounts"]
    lines.append("📦 Total comptes : <b>%d</b>" % acc["total"])
    for st, label in (("active", "🟢 Actifs"), ("suspended", "🟠 Suspendus"), ("expired", "🔴 Expirés")):
        lines.append("%s : <b>%d</b>" % (label, acc["by_status"].get(st, 0)))
    if acc["by_proto"]:
        lines.append("")
        for p, x in sorted(acc["by_proto"].items()):
            lines.append("• %s : %d actif(s) / %d" % (p.upper(), x.get("active", 0), x["total"]))
    if d.get("quota"):
        q = d["quota"]
        if not q.get("unlimited"):
            lines.append("\n💳 Quota restant : %s j" % q["remaining_days"])
    show(call, "\n".join(lines), kb([[btn("🔄 Actualiser", "stats"), back_home_btn()]]))


@bot.callback_query_handler(func=lambda c: c.data == "audit")
def cb_audit(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] not in ("owner", "admin"):
        return
    rows = store.list_audit(20)
    lines = ["🧾 <b>Dernières opérations</b>", ""]
    for r in rows:
        lines.append("• %s — %s (%s) → %s %s" % (esc(r["ts"][5:16]), esc(r["action"]),
                                                 esc(r["actor"]), esc(r["target"]), esc(r["result"])))
    if not rows:
        lines.append("Aucune opération.")
    show(call, "\n".join(lines), kb([[back_home_btn()]]))


# ---------------------------------------------------------------------------
# Demandes d'accès / accès non autorisé
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda c: c.data in ("ask_access", "contact_owner"))
def cb_ask_access(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    register_tg_user(call.from_user)
    uid = call.from_user.id
    pending[uid] = {"type": "access_request", "contact": call.data == "contact_owner"}
    label = "Demande d'accès" if call.data == "ask_access" else "Message au propriétaire"
    show(call, "📝 <b>%s</b>\n\nÉcrivez votre message en une seule fois :" % esc(label),
         kb([[btn("❌ Annuler", "cancel")]]))


def _handle_access_message(message):
    if not license_gate(message.chat.id):
        return
    uid = message.from_user.id
    ok, res = core.tg_request_access(uid, message.text)
    if not ok:
        if "déjà" in str(res) or "deja" in str(res):
            bot.send_message(message.chat.id, "ℹ️ Votre demande est déjà en attente de traitement.")
        else:
            bot.send_message(message.chat.id, "❌ %s" % esc(res))
        return
    row = core.get_tg_user(uid)
    markup = kb([[btn("✅ Accepter", "ar:%d:1" % res["id"]),
                  btn("❌ Refuser", "ar:%d:0" % res["id"])]])
    try:
        bot.send_message(
            SUPER_ADMIN,
            "📥 <b>Nouvelle demande d'accès</b>\n\n"
            "👤 Nom : %s\n🔗 Username : %s\n🆔 ID : <code>%s</code>\n📅 Date : %s\n\n"
            "💬 Message :\n%s"
            % (esc(row.get("first_name") or "N/A"),
               esc(("@" + row["username"]) if row.get("username") else "N/A"),
               uid, esc(res and store.now()), esc(message.text)),
            parse_mode="HTML", reply_markup=markup)
    except Exception:
        pass
    bot.send_message(message.chat.id, "✅ Votre demande a été envoyée au propriétaire.")


@bot.callback_query_handler(func=lambda c: c.data == "reqs")
def cb_requests(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] not in ("owner", "admin"):
        return
    ok, rows = core.list_access_requests(actor, "pending")
    if not rows:
        show(call, "📥 <b>Demandes d'accès</b>\n\nAucune demande en attente.",
             kb([[back_home_btn()]]))
        return
    lines = ["📥 <b>Demandes d'accès en attente</b>", ""]
    rows_kb = []
    for r in rows:
        lines.append("• <code>%s</code> %s (@%s)\n  %s — %s\n  « %s »" % (
            r["tg_id"], esc(r.get("first_name") or "N/A"), esc(r.get("tg_username") or "-"),
            esc(r["ts"]), "", esc(r["message"])))
        rows_kb.append([btn("✅ Accepter %s" % r["tg_id"], "ar:%d:1" % r["id"]),
                        btn("❌ Refuser", "ar:%d:0" % r["id"])])
    rows_kb.append([back_home_btn()])
    show(call, "\n".join(lines)[:3900], kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data.startswith("ar:"))
def cb_access_resolve(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] != "owner":
        bot.answer_callback_query(call.id, "⛔ Réservé au propriétaire.")
        return
    _, rid, accept = call.data.split(":")
    ok, res = core.resolve_access_request(actor, rid, accept == "1")
    if not ok:
        bot.answer_callback_query(call.id, str(res))
        return
    tg_id = res["tg_id"]
    try:
        txt = ("✅ Votre demande d'accès a été acceptée. Tapez /start pour ouvrir le menu."
               if res["accepted"] else
               "❌ Votre demande d'accès a été refusée. Contactez le propriétaire.")
        bot.send_message(tg_id, txt)
    except Exception:
        pass
    show(call, "✅ Demande traitée : %s" % esc(res["message"]), kb([[back_home_btn()]]))


# ---------------------------------------------------------------------------
# Gestion des utilisateurs Telegram / rôles (owner)
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda c: c.data == "admins")
def cb_admins(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] != "owner":
        bot.answer_callback_query(call.id, "⛔ Réservé au propriétaire.")
        return
    ok, users = core.tg_list(actor)
    lines = ["👥 <b>Utilisateurs Telegram enregistrés</b>", ""]
    rows_kb = []
    for u in users[:25]:
        lines.append("• <code>%s</code> %s (@%s) — %s%s" % (
            u["tg_id"], esc(u["first_name"] or "N/A"), esc(u["username"] or "-"),
            esc(u["role"]), " ⛔ bloqué" if u["blocked"] else ""))
        rows_kb.append([btn(("%s — %s" % (u["first_name"] or u["tg_id"], u["role"]))[:38],
                            "tu:%d" % u["tg_id"])])
    rows_kb.append([back_home_btn()])
    show(call, "\n".join(lines)[:3900], kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data.startswith("tu:"))
def cb_tg_user(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] != "owner":
        return
    tid = int(call.data.split(":")[1])
    row = core.get_tg_user(tid)
    if not row:
        show(call, "Utilisateur introuvable.", kb([[back_home_btn()]]))
        return
    role = core.tg_role(tid)
    text = ("👤 <b>Utilisateur Telegram</b>\n\n"
            "Nom : %s\nUsername : %s\nID : <code>%s</code>\n"
            "Première visite : %s\nDernière activité : %s\n"
            "Accès : <b>%s</b>\nBloqué : %s\nUtilisateur lié : %s" % (
                esc((row.get("first_name") or "") + " " + (row.get("last_name") or "")),
                esc("@" + row["username"] if row.get("username") else "-"), tid,
                esc(row["first_seen"]), esc(row["last_seen"]),
                esc(role["role"] if role else "non autorisé"),
                "oui" if row["blocked"] else "non", esc(row.get("panel_user") or "-")))
    rows_kb = [
        [btn("💬 Ouvrir une conversation", "mconv:%d" % tid),
         btn("📝 Envoyer un message", "mwrite:%d" % tid)],
        [btn("🛡️ Admin", "setr:%d:admin" % tid), btn("🧑‍💼 Revendeur", "setr:%d:reseller" % tid)],
        [btn("✅ Autoriser", "setr:%d:reseller" % tid), btn("❌ Révoquer", "revoke:%d" % tid)],
        [btn("🔙 Retour", "admins"), back_home_btn()],
    ]
    show(call, text, kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data.startswith("setr:"))
def cb_set_role(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] != "owner":
        bot.answer_callback_query(call.id, "⛔ Réservé au propriétaire.")
        return
    _, tid, role = call.data.split(":")
    ok, msg = core.set_tg_role(actor, int(tid), role)
    if not ok:
        bot.answer_callback_query(call.id, msg)
        return
    try:
        bot.send_message(int(tid), "✅ Votre accès au bot a été mis à jour (%s). Tapez /start." % role)
    except Exception:
        pass
    bot.answer_callback_query(call.id, msg)
    show(call, "✅ %s" % esc(msg), kb([[back_home_btn()]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("revoke:"))
def cb_revoke(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor or actor["role"] != "owner":
        return
    tid = int(call.data.split(":")[1])
    ok, msg = core.tg_authorize(actor, tid, False)
    bot.answer_callback_query(call.id, msg if ok else str(msg))
    show(call, "✅ Accès révoqué pour <code>%d</code>." % tid, kb([[back_home_btn()]]))


# ---------------------------------------------------------------------------
# Messagerie individuelle (super admin / admins)
# ---------------------------------------------------------------------------

def _require_msg_admin(uid):
    actor = actor_of(uid)
    if actor and actor["role"] in ("owner", "admin"):
        return actor
    return None


@bot.callback_query_handler(func=lambda c: c.data == "msg")
def cb_msg_panel(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        bot.answer_callback_query(call.id, "⛔ Accès réservé.")
        return
    users = store.query("SELECT * FROM tg_users ORDER BY last_seen DESC LIMIT 25")
    rows_kb = []
    for u in users:
        role = core.tg_role(u["tg_id"])
        mark = "🟢" if role else "⚪"
        rows_kb.append([btn("%s %s | ID:%s" % (mark, (u["first_name"] or "Utilisateur")[:22], u["tg_id"]),
                            "muser:%d" % u["tg_id"])])
    rows_kb.append([btn("🔍 Rechercher", "msearch")])
    rows_kb.append([btn("🔙 Retour", "cancel"), back_home_btn()])
    send_state.pop(call.from_user.id, None)
    show(call, "💬 <b>Messagerie</b>\n\nChoisissez un utilisateur enregistré :", kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data == "msearch")
def cb_msg_search(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        return
    pending[call.from_user.id] = {"type": "msg_search"}
    show(call, "🔍 <b>Rechercher un utilisateur</b>\n\nEnvoyez un nom, un @username ou un ID :",
         kb([[btn("❌ Annuler", "msg")]]))


def _show_user_matches(chat_id, actor, term):
    users = store.query(
        "SELECT * FROM tg_users WHERE lower(first_name) LIKE ? OR lower(username) LIKE ? "
        "OR CAST(tg_id AS TEXT) LIKE ? ORDER BY last_seen DESC LIMIT 15",
        ("%" + term.lower() + "%", "%" + term.lower() + "%", "%" + term + "%"))
    if not users:
        bot.send_message(chat_id, "Aucun utilisateur trouvé.", reply_markup=kb([[btn("🔙 Messagerie", "msg")]]))
        return
    rows_kb = [[btn("%s | @%s | ID:%s" % ((u["first_name"] or "Utilisateur")[:20],
                                          u["username"] or "-", u["tg_id"]),
                    "muser:%d" % u["tg_id"])] for u in users]
    rows_kb.append([btn("🔙 Messagerie", "msg")])
    bot.send_message(chat_id, "🔍 Résultats :", reply_markup=kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data.startswith("muser:"))
def cb_msg_user(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        return
    tid = int(call.data.split(":")[1])
    row = core.get_tg_user(tid)
    if not row:
        show(call, "Utilisateur introuvable.", kb([[btn("🔙 Messagerie", "msg")]]))
        return
    role = core.tg_role(tid)
    conv = core.conv_get_for_user(tid)
    text = ("👤 <b>%s</b>\n\nUsername : %s\nID : <code>%s</code>\n"
            "Première visite : %s\nDernière activité : %s\n"
            "Accès : <b>%s</b>\nStatut : %s\nConversation : %s" % (
                esc(row.get("first_name") or "Utilisateur"),
                esc("@" + row["username"] if row.get("username") else "-"),
                tid, esc(row["first_seen"]), esc(row["last_seen"]),
                esc(role["role"] if role else "non autorisé"),
                "bloqué" if row["blocked"] else "ok",
                ("ouverte (#%d)" % conv["id"]) if conv else "aucune"))
    rows_kb = [
        [btn("💬 Ouvrir une conversation", "mconv:%d" % tid)],
        [btn("🔙 Messagerie", "msg"), back_home_btn()],
    ]
    show(call, text, kb(rows_kb))


def _conversation_view(tg_id, conv_id):
    row = core.get_tg_user(tg_id)
    msgs = store.query("SELECT * FROM messages WHERE conv_id=? ORDER BY id DESC LIMIT 20", (conv_id,))
    lines = ["💬 <b>Conversation avec %s</b> (ID <code>%s</code>)" % (
        esc((row or {}).get("first_name") or tg_id), tg_id), ""]
    for m in reversed(msgs):
        arrow = "➡️" if m["direction"] == "out" else "⬅️"
        suffix = "" if m["delivered"] else " ❌ non livré"
        lines.append("%s [%s]%s\n%s" % (arrow, esc(m["ts"][5:16]), suffix, esc(m["text"])))
    if not msgs:
        lines.append("Aucun message.")
    lines.append("\n✍️ Envoyez votre message. Il ne sera transmis que si cette conversation reste ouverte.")
    return "\n".join(lines)[:3900]


@bot.callback_query_handler(func=lambda c: c.data.startswith("mconv:"))
def cb_conv_open(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        return
    tid = int(call.data.split(":")[1])
    ok, conv = core.conv_open(actor, tid)
    if not ok:
        bot.answer_callback_query(call.id, str(conv))
        return
    send_state[call.from_user.id] = {"conv_id": conv["id"], "tg_id": tid}
    show(call, _conversation_view(tid, conv["id"]),
         kb([[btn("🏁 Terminer la conversation", "mclose:%d" % conv["id"])],
             [btn("🔙 Messagerie", "msg"), back_home_btn()]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("mwrite:"))
def cb_conv_write(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        return
    tid = int(call.data.split(":")[1])
    ok, conv = core.conv_open(actor, tid)
    if not ok:
        bot.answer_callback_query(call.id, str(conv))
        return
    send_state[call.from_user.id] = {"conv_id": conv["id"], "tg_id": tid}
    bot.send_message(call.message.chat.id,
                     "✍️ Écrivez votre message pour %s (conversation #%d) :" % (tid, conv["id"]),
                     reply_markup=kb([[btn("🏁 Terminer la conversation", "mclose:%d" % conv["id"])],
                                      [btn("🔙 Retour", "muser:%d" % tid)]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("mreply:"))
def cb_conv_reply(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        return
    conv_id = int(call.data.split(":")[1])
    conv = store.query_one("SELECT * FROM conversations WHERE id=?", (conv_id,))
    if not conv:
        bot.answer_callback_query(call.id, "Conversation introuvable.")
        return
    send_state[call.from_user.id] = {"conv_id": conv_id, "tg_id": conv["tg_id"]}
    show(call, _conversation_view(conv["tg_id"], conv_id),
         kb([[btn("🏁 Terminer la conversation", "mclose:%d" % conv_id)],
             [btn("🔙 Messagerie", "msg"), back_home_btn()]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("mclose:"))
def cb_conv_close(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = _require_msg_admin(call.from_user.id)
    if not actor:
        return
    conv_id = int(call.data.split(":")[1])
    ok, msg = core.conv_close(actor, conv_id)
    st = send_state.get(call.from_user.id)
    if st and st.get("conv_id") == conv_id:
        send_state.pop(call.from_user.id, None)
    bot.answer_callback_query(call.id, msg if ok else str(msg))
    show(call, "🏁 Conversation #%d fermée. Aucun nouveau message ne sera envoyé vers cette conversation."
         % conv_id, kb([[btn("🔙 Messagerie", "msg"), back_home_btn()]]))


def _send_admin_message(message, state):
    if not license_gate(message.chat.id):
        return
    uid = message.from_user.id
    text = (message.text or "").strip()
    if not text:
        return
    conv_id = state.get("conv_id")
    ok, conv = core.conv_can_send(actor_of(uid), conv_id)
    if not ok:
        send_state.pop(uid, None)
        bot.send_message(message.chat.id,
                         "❌ %s" % esc(conv if isinstance(conv, str) else "Conversation fermée."),
                         reply_markup=kb([[btn("🔙 Messagerie", "msg")]]))
        return
    delivered = True
    err = ""
    try:
        bot.send_message(conv["tg_id"], "💬 <b>Message de %s</b>\n\n%s" % (
            esc(BRAND), esc(text)), parse_mode="HTML")
    except Exception as exc:
        delivered = False
        err = str(exc)
        if "403" in err or "blocked" in err.lower() or "deactivated" in err.lower():
            core.tg_mark_blocked(conv["tg_id"], True)
    core.conv_record(conv["tg_id"], "out", actor_of(uid)["username"], text,
                     delivered=delivered, conv_id=conv_id)
    store.audit(actor_of(uid)["username"], actor_of(uid)["role"], "tg_message",
                str(conv["tg_id"]), "ok" if delivered else "echec", err[:200])
    if delivered:
        bot.send_message(message.chat.id, "✅ Message livré à <code>%s</code>." % conv["tg_id"],
                         parse_mode="HTML",
                         reply_markup=kb([[btn("🏁 Terminer la conversation", "mclose:%d" % conv_id)],
                                          [btn("🔙 Messagerie", "msg")]]))
    else:
        bot.send_message(message.chat.id,
                         "❌ <b>Message non livré</b> : %s\nLa conversation reste ouverte." % esc(err[:300]),
                         parse_mode="HTML",
                         reply_markup=kb([[btn("🏁 Terminer la conversation", "mclose:%d" % conv_id)],
                                          [btn("🔙 Messagerie", "msg")]]))


# ---------------------------------------------------------------------------
# Protocoles : menu
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda c: c.data.startswith("p:"))
def cb_proto(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    proto = call.data[2:]
    if proto not in PROTO_LABELS:
        return
    lines = ["<b>%s — %s</b>" % (esc(PROTO_LABELS[proto]), esc(BRAND)), ""]
    if proto in XRAY_PROTOS:
        cfgs = [c for c in store.query("SELECT * FROM configs WHERE protocol=? AND enabled=1", (proto,))]
        if cfgs:
            lines.append("Configurations : " + ", ".join(
                "%s (%s/%s, %s)" % (c["name"], c["transport"], c["security"],
                                    ("nginx :%d%s" % (c["public_port"], c["path"])) if c["expose"] == "nginx"
                                    else ("%s:%d" % (c["listen"], c["port"]))) for c in cfgs))
        else:
            lines.append("⚠️ Aucune configuration %s active." % proto.upper())
    else:
        lines.append({"ssh": "OpenSSH 22, Dropbear 109/143, WS 80/443, Stunnel 447/777/442",
                      "zivpn": "ZIVPN UDP 5667", "udp": "UDP Custom 36712 (identifiants SSH)"}.get(proto, ""))
    rows = [[btn("➕ Créer un compte", "add:" + proto)]]
    if proto not in store.XRAY_CONFIG_ONLY:
        rows.append([btn("📋 Liste des comptes", "ls:" + proto),
                     btn("🔍 Rechercher", "sr:" + proto)])
        rows.append([btn("🔄 Renouveler", "rnl:" + proto),
                     btn("🗑️ Supprimer", "dll:" + proto)])
    rows.append([btn("🔙 Retour", "home")])
    show(call, "\n".join(lines), kb(rows))


# ---------------------------------------------------------------------------
# Création de compte (multi-étapes)
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda c: c.data.startswith("add:"))
def cb_add(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    proto = call.data[4:]
    if proto not in PROTO_LABELS or not core.can(actor["role"], "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own"):
        bot.answer_callback_query(call.id, "⛔ Accès refusé.")
        return
    if proto in XRAY_PROTOS:
        cfgs = store.query("SELECT * FROM configs WHERE protocol=? AND enabled=1 ORDER BY id", (proto,))
        if not cfgs:
            show(call, "❌ Aucune configuration %s active. Contactez le propriétaire." % esc(proto.upper()),
                 kb([[btn("🔙 Retour", "p:" + proto)]]))
            return
        if len(cfgs) > 1:
            rows = [[btn("%s (%s/%s)" % (c["name"], c["transport"], c["security"]),
                         "cfgsel:%s:%d" % (proto, c["id"]))] for c in cfgs]
            rows.append([btn("🔙 Retour", "p:" + proto)])
            show(call, "Choisissez la configuration pour le compte %s :" % esc(proto.upper()), kb(rows))
            return
        _ask_username(call.message.chat.id, call.from_user.id, proto, cfgs[0]["id"])
    else:
        _ask_username(call.message.chat.id, call.from_user.id, proto, None)


@bot.callback_query_handler(func=lambda c: c.data.startswith("cfgsel:"))
def cb_cfgsel(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    _, proto, cid = call.data.split(":")
    _ask_username(call.message.chat.id, call.from_user.id, proto, int(cid))


def _ask_username(chat_id, uid, proto, config_id):
    pending[uid] = {"type": "create_username", "proto": proto, "config_id": config_id}
    msg = bot.send_message(
        chat_id,
        "👤 <b>Création %s</b>\n\nÉtape 1/3 — Nom d'utilisateur\n"
        "📌 2 à 32 caractères : lettres, chiffres, _ et -\n📌 Exemple : <code>jean01</code>"
        % esc(PROTO_LABELS.get(proto, proto)),
        parse_mode="HTML",
        reply_markup=kb([[btn("❌ Annuler", "p:" + proto)]]))
    bot.register_next_step_handler(msg, _step_create)


def _step_create(message):
    if not license_gate(message.chat.id):
        return
    uid = message.from_user.id
    st = pending.get(uid)
    if not st:
        return
    if not message.text or message.text.startswith("/"):
        return
    if st["type"] == "create_username":
        uname = message.text.strip()
        if not store.NAME_RE.match(uname):
            msg = bot.send_message(message.chat.id,
                                   "❌ Nom invalide (2-32 caractères, lettres/chiffres/_/-).\nRéessayez :",
                                   reply_markup=kb([[btn("❌ Annuler", "p:" + st["proto"])]]))
            bot.register_next_step_handler(msg, _step_create)
            return
        st["username"] = uname
        if st["proto"] in SYS_PROTOS:
            st["type"] = "create_password"
            msg = bot.send_message(message.chat.id,
                                   "🔑 Étape 2/3 — Mot de passe (4 à 64 caractères ASCII) :",
                                   reply_markup=kb([[btn("❌ Annuler", "p:" + st["proto"])]]))
            bot.register_next_step_handler(msg, _step_create)
        else:
            st["type"] = "create_days"
            msg = bot.send_message(message.chat.id,
                                   "⏳ Étape 2/2 — Durée en jours (ex: <code>30</code>) :",
                                   parse_mode="HTML",
                                   reply_markup=kb([[btn("❌ Annuler", "p:" + st["proto"])]]))
            bot.register_next_step_handler(msg, _step_create)
    elif st["type"] == "create_password":
        pw = message.text.strip()
        if not store.PW_RE.match(pw):
            msg = bot.send_message(message.chat.id,
                                   "❌ Mot de passe invalide (4-64 caractères ASCII).\nRéessayez :",
                                   reply_markup=kb([[btn("❌ Annuler", "p:" + st["proto"])]]))
            bot.register_next_step_handler(msg, _step_create)
            return
        st["password"] = pw
        st["type"] = "create_days"
        msg = bot.send_message(message.chat.id,
                               "⏳ Étape 3/3 — Durée en jours (ex: <code>30</code>) :",
                               parse_mode="HTML",
                               reply_markup=kb([[btn("❌ Annuler", "p:" + st["proto"])]]))
        bot.register_next_step_handler(msg, _step_create)
    elif st["type"] == "create_days":
        if not message.text.strip().isdigit():
            msg = bot.send_message(message.chat.id, "❌ Entrez un nombre entier de jours :",
                                   reply_markup=kb([[btn("❌ Annuler", "p:" + st["proto"])]]))
            bot.register_next_step_handler(msg, _step_create)
            return
        pending.pop(uid, None)
        actor = actor_of(uid)
        ok, res = core.create_account(actor, st["proto"], st["username"], int(message.text.strip()),
                                      password=st.get("password"), config_id=st.get("config_id"))
        if not ok:
            bot.send_message(message.chat.id, "❌ %s" % esc(res), parse_mode="HTML",
                             reply_markup=kb([[btn("🔙 Retour", "p:" + st["proto"])]]))
            return
        _send_account_detail(message.chat.id, actor, res["proto"], res["username"],
                             res.get("config_id"), created=res)


def _format_links(links):
    lines = []
    labels = {"link": "Lien", "config": "Configuration WireGuard", "address": "Adresse",
              "private_key": "Clé privée", "public_key": "Clé publique",
              "preshared_key": "Clé pré-partagée", "allowed_ips": "AllowedIPs",
              "endpoint": "Endpoint", "host": "Hôte", "port": "Port", "path": "PATH",
              "sni": "SNI", "username": "Utilisateur", "password": "Mot de passe",
              "method": "Méthode", "uri": "URI"}
    for k in ("link", "uri", "config", "host", "port", "path", "sni", "username",
              "password", "method", "address", "private_key", "public_key",
              "preshared_key", "allowed_ips", "endpoint"):
        if k in links:
            v = links[k]
            if v in (None, ""):
                continue
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            lines.append("🔗 <b>%s</b> :\n<code>%s</code>" % (esc(labels.get(k, k)), esc(v)))
    return "\n".join(lines)


def _send_account_detail(chat_id, actor, proto, username, config_id=None, created=None):
    ok, d = core.account_detail(actor, proto, username, config_id)
    if not ok:
        bot.send_message(chat_id, "❌ %s" % esc(d))
        return
    lines = ["✅ <b>Compte %s (%s)</b>" % (esc(username), esc(proto.upper())), ""]
    status_txt = {"active": "🟢 Actif", "suspended": "🟠 Suspendu", "expired": "🔴 Expiré"}
    lines.append("📅 Expiration : <b>%s</b> (%s j restants)" % (d["expiry"], d["remaining_days"]))
    lines.append("📌 Statut : %s" % status_txt.get(d["status"], d["status"]))
    if d.get("config_name"):
        lines.append("⚙️ Configuration : <b>%s</b>" % esc(d["config_name"]))
    lines.append("🔌 Connexion : <code>%s</code>" % esc(d.get("connection") or "-"))
    lines.append("📊 Trafic : %s%s" % (
        _fmt_bytes(d["used_bytes"]),
        (" / " + _fmt_bytes(d["quota_bytes"])) if d.get("quota_bytes") else " / illimité"))
    if d.get("links"):
        lines.append("")
        lines.append(_format_links(d["links"]))
    if created and created.get("password"):
        lines += ["", "🔑 <b>Mot de passe (affiché une seule fois)</b> : <code>%s</code>" %
                  esc(created["password"])]
    markup = kb([
        [btn("🔄 Renouveler", "rn:%d" % d["id"]), btn("✏️ Quota", "qt:%d" % d["id"])],
        ([btn("🟠 Suspendre", "sp:%d" % d["id"])] if d["status"] != "suspended"
         else [btn("🟢 Réactiver", "rs:%d" % d["id"])]) +
        [btn("🗑️ Supprimer", "dl:%d" % d["id"])],
        [btn("📋 Liste", "ls:" + proto), btn("🏠 Menu principal", "home")],
    ])
    bot.send_message(chat_id, "\n".join(lines)[:4000], parse_mode="HTML", reply_markup=markup)


def _fmt_bytes(n):
    try:
        n = float(n or 0)
    except Exception:
        return "0"
    for u in ("o", "Ko", "Mo", "Go", "To"):
        if n < 1024:
            return ("%.0f %s" % (n, u)) if u == "o" else ("%.1f %s" % (n, u))
        n /= 1024.0
    return "%.1f Po" % n


# ---------------------------------------------------------------------------
# Comptes : liste, recherche, détail, renouvellement, suspension, suppression
# ---------------------------------------------------------------------------

@bot.callback_query_handler(func=lambda c: c.data.startswith("ls:"))
def cb_list(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    proto = call.data[3:]
    ok, rows = core.list_accounts(actor, proto=proto)
    if not ok:
        show(call, "❌ %s" % esc(rows))
        return
    if not rows:
        show(call, "📋 Aucun compte %s." % esc(proto.upper()),
             kb([[btn("➕ Créer", "add:" + proto)], [btn("🔙 Retour", "p:" + proto)]]))
        return
    lines = ["📋 <b>Comptes %s</b> (%d)" % (esc(proto.upper()), len(rows)), "",
             "Sélectionnez un compte pour voir sa fiche :"]
    rows_kb = []
    st_map = {"active": "🟢", "suspended": "🟠", "expired": "🔴"}
    for a in rows[:30]:
        rows_kb.append([btn("%s %s | %s | %s j" % (
            st_map.get(a["status"], "•"), a["username"], a["expiry"], a["remaining_days"]),
            "dt:%d" % a["id"])])
    rows_kb.append([btn("🔍 Rechercher", "sr:" + proto), btn("🔙 Retour", "p:" + proto)])
    show(call, "\n".join(lines), kb(rows_kb))


def _client_by_id(cid):
    return store.query_one("SELECT * FROM clients WHERE id=?", (int(cid),))


@bot.callback_query_handler(func=lambda c: c.data.startswith("dt:"))
def cb_detail(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        bot.answer_callback_query(call.id, "Compte introuvable.")
        return
    try:
        _send_account_detail(call.message.chat.id, actor, c["proto"], c["username"], c["config_id"])
    except PermissionError as exc:
        bot.answer_callback_query(call.id, str(exc))


@bot.callback_query_handler(func=lambda c: c.data.startswith("sr:"))
def cb_search(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    proto = call.data[3:]
    pending[call.from_user.id] = {"type": "search", "proto": proto}
    show(call, "🔍 <b>Rechercher un compte %s</b>\n\nEnvoyez un nom ou un début de nom :" %
         esc(proto.upper()), kb([[btn("🔙 Retour", "p:" + proto)]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("rnl:"))
def cb_renew_list(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    proto = call.data[4:]
    ok, rows = core.list_accounts(actor, proto=proto)
    rows_kb = [[btn("%s | %s" % (a["username"], a["expiry"]), "rn:%d" % a["id"])] for a in rows[:25]]
    rows_kb.append([btn("🔙 Retour", "p:" + proto)])
    show(call, "🔄 Choisissez le compte %s à renouveler :" % esc(proto.upper()), kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data.startswith("dll:"))
def cb_delete_list(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    proto = call.data[4:]
    ok, rows = core.list_accounts(actor, proto=proto)
    rows_kb = [[btn("%s | %s" % (a["username"], a["expiry"]), "dl:%d" % a["id"])] for a in rows[:25]]
    rows_kb.append([btn("🔙 Retour", "p:" + proto)])
    show(call, "🗑️ Choisissez le compte %s à supprimer :" % esc(proto.upper()), kb(rows_kb))


@bot.callback_query_handler(func=lambda c: c.data.startswith("rn:"))
def cb_renew(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        return
    pending[call.from_user.id] = {"type": "renew_days", "id": c["id"]}
    bot.send_message(call.message.chat.id,
                     "🔄 <b>Renouveler %s (%s)</b>\n\nNombre de jours à ajouter :" %
                     (esc(c["username"]), esc(c["proto"].upper())), parse_mode="HTML",
                     reply_markup=kb([[btn("❌ Annuler", "p:" + c["proto"])]]))


def _do_renew(message, st):
    if not message.text.strip().isdigit():
        msg = bot.send_message(message.chat.id, "❌ Entrez un nombre entier de jours :")
        bot.register_next_step_handler(msg, _step_account_input)
        return
    c = _client_by_id(st["id"])
    actor = actor_of(message.from_user.id)
    if not c:
        return
    try:
        ok, res = core.renew_account(actor, c["proto"], c["username"], int(message.text.strip()),
                                     c["config_id"])
    except core.PermissionError as exc:
        bot.send_message(message.chat.id, "❌ %s" % esc(exc))
        return
    if not ok:
        bot.send_message(message.chat.id, "❌ %s" % esc(res))
        return
    bot.send_message(message.chat.id, "✅ %s" % esc(res),
                     reply_markup=kb([[btn("👤 Voir la fiche", "dt:%d" % c["id"])],
                                      [btn("🏠 Menu principal", "home")]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("sp:"))
def cb_suspend(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        return
    try:
        ok, res = core.suspend_account(actor, c["proto"], c["username"], c["config_id"])
    except core.PermissionError as exc:
        bot.answer_callback_query(call.id, str(exc))
        return
    bot.send_message(call.message.chat.id, ("✅ %s" if ok else "❌ %s") % esc(res),
                     reply_markup=kb([[btn("👤 Fiche", "dt:%d" % c["id"])], [btn("🏠 Menu", "home")]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("rs:"))
def cb_resume(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        return
    try:
        ok, res = core.resume_account(actor, c["proto"], c["username"], c["config_id"])
    except core.PermissionError as exc:
        bot.answer_callback_query(call.id, str(exc))
        return
    bot.send_message(call.message.chat.id, ("✅ %s" if ok else "❌ %s") % esc(res),
                     reply_markup=kb([[btn("👤 Fiche", "dt:%d" % c["id"])], [btn("🏠 Menu", "home")]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("qt:"))
def cb_quota(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        return
    pending[call.from_user.id] = {"type": "quota_mb", "id": c["id"]}
    current = ("%d Mo" % round((c["quota_bytes"] or 0) / 1048576)) if c["quota_bytes"] else "illimité"
    bot.send_message(call.message.chat.id,
                     "✏️ <b>Quota trafic de %s</b>\nQuota actuel : %s\n\n"
                     "Envoyez le nouveau quota en Mo (0 = illimité) :" % (esc(c["username"]), current),
                     parse_mode="HTML", reply_markup=kb([[btn("❌ Annuler", "dt:%d" % c["id"])]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("dl:"))
def cb_delete(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        return
    send_state[call.from_user.id] = {"delete_id": c["id"]}
    show(call, "🗑️ <b>Confirmer la suppression</b>\n\nSupprimer définitivement <b>%s</b> (%s) du moteur ?"
         % (esc(c["username"]), esc(c["proto"].upper())),
         kb([[btn("✅ Confirmer", "dlc:%d" % c["id"]), btn("❌ Annuler", "dt:%d" % c["id"])]]))


@bot.callback_query_handler(func=lambda c: c.data.startswith("dlc:"))
def cb_delete_confirm(call):
    if not license_gate(call.message.chat.id if getattr(call, 'message', None) else None, call=call):
        return
    actor = actor_of(call.from_user.id)
    if not actor:
        return
    c = _client_by_id(call.data.split(":")[1])
    if not c:
        return
    try:
        ok, res = core.delete_account(actor, c["proto"], c["username"], c["config_id"])
    except core.PermissionError as exc:
        bot.answer_callback_query(call.id, str(exc))
        return
    if not ok:
        bot.answer_callback_query(call.id, str(res))
        return
    show(call, "✅ %s" % esc(res), kb([[btn("📋 Liste", "ls:" + c["proto"])],
                                       [btn("🏠 Menu principal", "home")]]))


# ---------------------------------------------------------------------------
# Saisies texte génériques (états)
# ---------------------------------------------------------------------------

def _step_account_input(message):
    if not license_gate(message.chat.id):
        return
    uid = message.from_user.id
    st = pending.get(uid)
    if not st:
        return
    if not message.text or message.text.startswith("/"):
        return
    typ = st.get("type")
    if typ == "access_request":
        pending.pop(uid, None)
        _handle_access_message(message)
        return
    actor = actor_of(uid)
    if not actor:
        return
    if typ == "renew_days":
        pending.pop(uid, None)
        _do_renew(message, st)
    elif typ == "quota_mb":
        pending.pop(uid, None)
        c = _client_by_id(st["id"])
        try:
            mb = float(message.text.strip().replace(",", "."))
            if mb < 0:
                raise ValueError()
        except ValueError:
            bot.send_message(message.chat.id, "❌ Nombre invalide.")
            return
        try:
            ok, res = core.set_account_quota(actor, c["proto"], c["username"],
                                             int(mb * 1024 * 1024), c["config_id"])
        except core.PermissionError as exc:
            bot.send_message(message.chat.id, "❌ %s" % esc(exc))
            return
        bot.send_message(message.chat.id, ("✅ %s" if ok else "❌ %s") % esc(res),
                         reply_markup=kb([[btn("👤 Fiche", "dt:%d" % c["id"])]]))
    elif typ == "search":
        pending.pop(uid, None)
        proto = st["proto"]
        ok, rows = core.list_accounts(actor, proto=proto, search=message.text.strip())
        if not rows:
            bot.send_message(message.chat.id, "Aucun compte trouvé.",
                             reply_markup=kb([[btn("🔙 Retour", "p:" + proto)]]))
            return
        rows_kb = [[btn("%s | %s | %s" % (a["username"], a["expiry"], a["status"]),
                        "dt:%d" % a["id"])] for a in rows[:25]]
        rows_kb.append([btn("🔙 Retour", "p:" + proto)])
        bot.send_message(message.chat.id, "🔍 Résultats :", reply_markup=kb(rows_kb))
    elif typ == "msg_search":
        pending.pop(uid, None)
        _show_user_matches(message.chat.id, actor, message.text.strip())


def _handle_incoming_user_text(message):
    if not license_gate(message.chat.id):
        return
    """Message libre d'un utilisateur (réponse à une conversation ou contact)."""
    uid = message.from_user.id
    actor = actor_of(uid)
    if not actor:
        text, markup = unauthorized_view(uid)
        bot.send_message(message.chat.id, text, parse_mode="HTML", reply_markup=markup)
        return
    # Un utilisateur qui répond dans une conversation ouverte déclenche une
    # nouvelle conversation si la précédente est fermée.
    conv = core.conv_get_for_user(uid)
    if conv is None:
        try:
            core.conv_record(uid, "in", actor["username"], message.text)
        except Exception:
            pass
        conv = core.conv_get_for_user(uid)
    else:
        core.conv_record(uid, "in", actor["username"], message.text, conv_id=conv["id"])
    if conv:
        markup = kb([[btn("💬 Répondre", "mreply:%d" % conv["id"])]])
        for admin_id in admin_ids():
            if admin_id == uid:
                continue
            try:
                bot.send_message(admin_id,
                                 "💬 <b>Message reçu de %s</b> (<code>%s</code>)\n\n%s" % (
                                     esc(actor["username"]), uid, esc(message.text[:1500])),
                                 parse_mode="HTML", reply_markup=markup)
            except Exception:
                pass
    bot.send_message(message.chat.id, "✅ Message transmis. Tapez /start pour le menu.")


@bot.message_handler(content_types=["text"])
def message_dispatcher(message):
    if not license_gate(message.chat.id):
        return
    uid = message.from_user.id
    if message.text.startswith("/"):
        return
    register_tg_user(message.from_user)
    st = pending.get(uid)
    if st:
        _step_account_input(message)
        return
    if uid in send_state:
        st = send_state.get(uid)
        if st and st.get("conv_id"):
            _send_admin_message(message, st)
            return
        send_state.pop(uid, None)
    if message.text and message.text.startswith("/"):
        return
    _handle_incoming_user_text(message)


def _expiry_loop():
    while True:
        try:
            core.cleanup_expired("expiry")
            core.refresh_traffic()
        except Exception:
            pass
        threading.Event().wait(300)


def main():
    os.makedirs(store.BOT_DIR, exist_ok=True)
    threading.Thread(target=_expiry_loop, daemon=True).start()
    bot.infinity_polling()


if __name__ == "__main__":
    main()
