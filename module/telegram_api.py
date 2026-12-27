"""CONTINENT TUNNEL - envoi de messages Telegram (API Bot, sans dependance)."""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

import store


def bot_config():
    path = os.path.join(store.BOT_DIR, "config.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def bot_token():
    return bot_config().get("bot_token", "")


def send_message(tg_id, text, parse_mode="HTML", timeout=10):
    """Retourne (ok, description). N'annonce jamais un succes si Telegram refuse."""
    token = bot_token()
    if not token:
        return False, "Bot Telegram non configure."
    params = {"chat_id": str(int(tg_id)), "text": str(text)[:4096]}
    if parse_mode:
        params["parse_mode"] = parse_mode
    data = urllib.parse.urlencode(params).encode("utf-8")
    url = "https://api.telegram.org/bot%s/sendMessage" % token
    try:
        req = urllib.request.Request(url, data=data, method="POST")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
            if body.get("ok"):
                return True, "ok"
            return False, body.get("description", "Telegram a refuse le message.")
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8", errors="replace"))
            desc = body.get("description", str(exc))
        except Exception:
            desc = str(exc)
        if exc.code == 403:
            return False, "Utilisateur bloque ou compte supprime: %s" % desc
        return False, "Telegram: %s" % desc
    except Exception as exc:
        return False, "Erreur reseau Telegram: %s" % exc
