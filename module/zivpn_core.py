"""CONTINENT TUNNEL - comptes ZIVPN (moteur udp-zivpn)."""
import json
import os
import re
import subprocess
from datetime import datetime, timedelta

ZIVPN_CONFIG = os.environ.get("CONTINENT_ZIVPN_CONFIG", "/etc/zivpn/config.json")
ZIVPN_USERS = os.environ.get("CONTINENT_ZIVPN_USERS", "/etc/zivpn/user.txt")
NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{2,32}$")
PASS_RE = re.compile(r"^[\x21-\x7e]{4,64}$")
NO_RESTART = os.environ.get("CONTINENT_NO_RESTART", "0") == "1"


def _restart():
    if not NO_RESTART:
        subprocess.run(["systemctl", "restart", "zivpn"], capture_output=True)


def _load_users():
    users = {}
    if not os.path.exists(ZIVPN_USERS):
        return users
    try:
        with open(ZIVPN_USERS, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) >= 3:
                    users[parts[0]] = {"password": parts[1], "expiry": parts[2], "active": True}
                elif len(parts) == 2:
                    users[parts[0]] = {"password": parts[1], "expiry": "2099-01-01", "active": True}
    except OSError:
        pass
    return users


def _save_users(users):
    os.makedirs(os.path.dirname(ZIVPN_USERS) or ".", exist_ok=True)
    tmp = ZIVPN_USERS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for uname, info in users.items():
            if info.get("active", True):
                f.write("%s %s %s\n" % (uname, info["password"], info["expiry"]))
    os.replace(tmp, ZIVPN_USERS)
    _sync_config(users)
    _restart()


def _sync_config(users):
    """Ecrit la liste des mots de passe actifs dans le JSON du moteur ZIVPN."""
    try:
        with open(ZIVPN_CONFIG, "r", encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception:
        return
    active = [info["password"] for info in users.values() if info.get("active", True)]
    if isinstance(cfg, dict):
        cfg["config"] = active
        tmp = ZIVPN_CONFIG + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        os.replace(tmp, ZIVPN_CONFIG)


def create_zivpn_account(username, password, days, created_by_id=None):
    if not NAME_RE.match(str(username or "")):
        return False, "❌ Nom d'utilisateur invalide."
    if not PASS_RE.match(str(password or "")):
        return False, "❌ Mot de passe invalide."
    try:
        days = int(days)
    except Exception:
        return False, "❌ Duree invalide."
    if days < 1 or days > 3650:
        return False, "❌ Duree invalide."
    users = _load_users()
    if username in users:
        return False, f"❌ Le nom d'utilisateur <code>{username}</code> existe déjà."
    if password in [v["password"] for v in users.values()]:
        return False, "❌ Ce mot de passe est déjà utilisé."
    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    users[username] = {"password": password, "expiry": expiry, "active": True}
    try:
        _save_users(users)
    except OSError as exc:
        return False, f"❌ Ecriture ZIVPN impossible: {exc}"
    return True, (
        f"👤 Username: <code>{username}</code>\n"
        f"🔑 Password: <code>{password}</code>\n"
        f"⏳ Expiry: <code>{expiry}</code>\n"
        f"🔌 Port ZIVPN: UDP 5667\n"
        f"✅ Développé par 🜲 CONTINENT TUNNEL.✅"
    )


def set_zivpn_expiry(username, expiry):
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    users[username]["expiry"] = str(expiry)
    _save_users(users)
    return True, f"✅ Compte <code>{username}</code> renouvelé jusqu'au <b>{expiry}</b>."


def renew_zivpn_account(username, days, created_by_id=None):
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    try:
        days = int(days)
    except Exception:
        return False, "❌ Duree invalide."
    try:
        base = datetime.strptime(users[username]["expiry"][:10], "%Y-%m-%d").date()
    except Exception:
        base = datetime.now().date()
    start = max(base, datetime.now().date())
    new_expiry = (datetime.combine(start, datetime.min.time()) + timedelta(days=days)).strftime("%Y-%m-%d")
    return set_zivpn_expiry(username, new_expiry)


def delete_zivpn_account(username):
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    del users[username]
    _save_users(users)
    return True, f"✅ Compte <code>{username}</code> supprimé."


def suspend_zivpn_account(username):
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    users[username]["active"] = False
    _save_users(users)
    return True, f"🔒 Compte <code>{username}</code> suspendu."


def resume_zivpn_account(username):
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    users[username]["active"] = True
    _save_users(users)
    return True, f"🔓 Compte <code>{username}</code> réactivé."


def reset_zivpn_password(username, password):
    if not PASS_RE.match(str(password or "")):
        return False, "❌ Mot de passe invalide."
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    if password in [v["password"] for k, v in users.items() if k != username]:
        return False, "❌ Ce mot de passe est déjà utilisé."
    users[username]["password"] = password
    _save_users(users)
    return True, f"✅ Mot de passe mis à jour pour <code>{username}</code>."


def get_zivpn_usernames():
    return list(_load_users().keys())


def get_zivpn_account_details(username):
    users = _load_users()
    if username not in users:
        return False, f"❌ Compte <code>{username}</code> introuvable."
    info = users[username]
    return True, (
        f"👤 Username : <code>{username}</code>\n"
        f"📅 Expiry   : <code>{info['expiry']}</code>\n"
        f"🔐 Statut   : {'🟢 Actif' if info.get('active', True) else '🔒 Suspendu'}\n"
        f"🔌 Port ZIVPN : UDP 5667"
    )
