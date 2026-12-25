#!/usr/bin/env python3
"""CONTINENT TUNNEL Telegram bot (refonte).

English by default. Same backend, same database, same permissions —
NO independent business logic: every action calls the FastAPI backend.
Bound to super-admin via token + telegram_user_id (set in terminal).

Environment:
  CT_BOT_TOKEN       Telegram bot token
  CT_SUPER_ADMIN_TG  telegram user id allowed to use the bot
  CT_API             backend URL (default http://127.0.0.1:8000)
  CT_API_TOKEN       backend bearer token, or CT_API_USER + CT_API_PASS (login)
"""
import os
import json
import urllib.request

API = os.environ.get("CT_API", "http://127.0.0.1:8000")
TOKEN = os.environ.get("CT_BOT_TOKEN", "")           # Telegram bot token
SUPER_ADMIN_TG = os.environ.get("CT_SUPER_ADMIN_TG", "")
# Backend authentication (the API requires a bearer token for every call):
#   either CT_API_TOKEN directly, or CT_API_USER + CT_API_PASS (login done once, then cached)
API_TOKEN = os.environ.get("CT_API_TOKEN", "")
API_USER = os.environ.get("CT_API_USER", "")
API_PASS = os.environ.get("CT_API_PASS", "")
_token_cache = {"t": API_TOKEN}

try:
    import telebot
except ImportError:
    telebot = None


def backend_token() -> str:
    """Real backend token: direct env token, else login once with CT_API_USER/CT_API_PASS."""
    if _token_cache["t"]:
        return _token_cache["t"]
    if API_USER and API_PASS:
        r = api("POST", "/api/auth/login", {"username": API_USER, "password": API_PASS}, use_token=False)
        if r["ok"] and r["data"].get("access_token"):
            _token_cache["t"] = r["data"]["access_token"]
            return _token_cache["t"]
    return ""


def api(method: str, path: str, body: dict | None = None, token: str | None = None,
        use_token: bool = True) -> dict:
    """Single gateway to the backend. Bot never touches the DB directly."""
    tok = token if token is not None else (backend_token() if use_token else "")
    if use_token and not tok and path != "/api/auth/login":
        return {"ok": False, "error": "bot not authenticated: set CT_API_TOKEN or CT_API_USER/CT_API_PASS"}
    headers = {"Content-Type": "application/json"}
    if tok:
        headers["Authorization"] = f"Bearer {tok}"
    req = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body else None,
        method=method,
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return {"ok": True, "data": json.loads(r.read().decode() or "{}")}
    except urllib.error.HTTPError as e:
        return {"ok": False, "error": e.read().decode()[:200]}
    except Exception as e:
        return {"ok": False, "error": str(e)[:200]}


def is_super_admin(tg_id: int) -> bool:
    return str(tg_id) == SUPER_ADMIN_TG


def main():
    if telebot is None or not TOKEN:
        print("telebot not installed or CT_BOT_TOKEN missing — bot disabled")
        return
    bot = telebot.TeleBot(TOKEN)

    @bot.message_handler(commands=["start", "help"])
    def start(m):
        if not is_super_admin(m.from_user.id):
            return bot.reply_to(m, "Not authorized.")
        auth_state = "authenticated" if backend_token() else "NOT authenticated (set CT_API_TOKEN or CT_API_USER/CT_API_PASS)"
        bot.reply_to(m,
            "CONTINENT TUNNEL bot\n"
            "/users — list users\n"
            "/clients — list clients\n"
            "/quotas — my quota\n"
            "/stats — traffic\n"
            f"Backend: {auth_state}\n"
            "All rules enforced by the backend (hierarchy, durations, quotas).")

    @bot.message_handler(commands=["users"])
    def users(m):
        if not is_super_admin(m.from_user.id):
            return bot.reply_to(m, "Not authorized.")
        r = api("GET", "/api/users/?per=20")
        if not r["ok"]:
            return bot.reply_to(m, f"Error: {r['error']}")
        lines = [f"@{i['username']} — {i['role']} ({i['status']})" for i in r["data"].get("items", [])]
        bot.reply_to(m, "\n".join(lines) or "No users")

    @bot.message_handler(commands=["clients"])
    def clients(m):
        if not is_super_admin(m.from_user.id):
            return bot.reply_to(m, "Not authorized.")
        r = api("GET", "/api/clients/?per=20")
        if not r["ok"]:
            return bot.reply_to(m, f"Error: {r['error']}")
        lines = [f"@{i['username']} — {i['config']} — {i['status']}" for i in r["data"].get("items", [])]
        bot.reply_to(m, "\n".join(lines) or "No clients")

    @bot.message_handler(commands=["quotas"])
    def quotas(m):
        if not is_super_admin(m.from_user.id):
            return bot.reply_to(m, "Not authorized.")
        r = api("GET", "/api/quotas/me")
        bot.reply_to(m, json.dumps(r.get("data", r), indent=2) if r["ok"] else f"Error: {r['error']}")

    @bot.message_handler(commands=["stats"])
    def stats(m):
        if not is_super_admin(m.from_user.id):
            return bot.reply_to(m, "Not authorized.")
        r = api("GET", "/api/stats/traffic")
        if not r["ok"]:
            return bot.reply_to(m, f"Error: {r['error']}")
        lines = [f"@{i['username']}: {i['used_gb']}/{i['quota_gb']} GB" for i in r["data"]]
        bot.reply_to(m, "\n".join(lines) or "No data")

    @bot.message_handler(func=lambda m: True)
    def fallback(m):
        bot.reply_to(m, "Unknown command. Use /help")

    bot.infinity_polling()


if __name__ == "__main__":
    main()
