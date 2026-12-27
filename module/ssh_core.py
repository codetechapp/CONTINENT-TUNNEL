"""CONTINENT TUNNEL - comptes SSH systeme (OpenSSH / Dropbear / UDP Custom partagent le compte)."""
import re
import shlex
import subprocess
from datetime import datetime, timedelta

BRAND = "🜲 CONTINENT TUNNEL"
NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{2,32}$")
_PASS_RE = re.compile(r"^[\x21-\x7e]{4,64}$")


def _run(cmd):
    if isinstance(cmd, str):
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    else:
        result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode, (result.stdout or "").strip(), (result.stderr or "").strip()


def _check_name(username):
    return bool(NAME_RE.match(str(username or "")))


def _user_exists(username):
    return _run(["id", username])[0] == 0


def create_ssh_account(username, password, days, created_by_id=None):
    if not _check_name(username):
        return False, "❌ Nom d'utilisateur invalide."
    if not _PASS_RE.match(str(password or "")):
        return False, "❌ Mot de passe invalide (4-64 caracteres ASCII)."
    if _user_exists(username):
        return False, f"❌ L'utilisateur <code>{username}</code> existe déjà."
    try:
        days = int(days)
    except Exception:
        return False, "❌ Duree invalide."
    if days < 1 or days > 3650:
        return False, "❌ Duree invalide."
    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    rc, out, err = _run(["useradd", "-e", expiry, "-s", "/bin/false", "-M", username])
    if rc != 0:
        return False, f"❌ Echec useradd: {err or out}"
    rc, out, err = _run("printf '%%s:%%s\\n' %s %s | chpasswd" % (
        shlex.quote(username), shlex.quote(str(password))))
    if rc != 0:
        _run(["userdel", "-r", username])
        return False, f"❌ Echec chpasswd: {err or out}"
    ip = subprocess.getoutput("curl -s ifconfig.me").strip() or "N/A"
    domain = subprocess.getoutput("cat /etc/xray/domain 2>/dev/null || echo 'N/A'").strip()
    slowdns_pub = subprocess.getoutput("cat /etc/slowdns/server.pub 2>/dev/null || echo 'N/A'").strip()
    ns_domain = subprocess.getoutput("cat /etc/slowdns/nsdomain 2>/dev/null || echo 'N/A'").strip()
    return True, (
        f"👤 Username: <code>{username}</code>\n"
        f"🔑 Password: <code>{password}</code>\n"
        f"⏳ Expiry: <code>{expiry}</code>\n"
        f"🖥️ IP: <code>{ip}</code>\n"
        f"🌐 Host: <code>{domain}</code>\n"
        f"🔌 Port SSH: <code>22</code>\n"
        f"🔌 Port Dropbear: <code>109, 143</code>\n"
        f"🔌 Port WS: <code>80 (NTLS) / 443 (TLS)</code>\n"
        f"🔌 Port Stunnel: <code>447, 777, 442</code>\n"
        f"🔌 Port UDP-Custom: <code>36712</code>\n"
        f"📛 NS Domain: <code>{ns_domain}</code>\n"
        f"🔥 PUB Key: <code>{slowdns_pub}</code>\n"
        f"📡 UDP Custom: <code>{ip}:1-65535@{username}:{password}</code>\n"
        f"✅ Développé par 🜲 CONTINENT TUNNEL.✅"
    )


def set_ssh_expiry(username, expiry):
    if not _check_name(username):
        return False, "❌ Nom d'utilisateur invalide."
    if not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    rc, out, err = _run(["chage", "-E", str(expiry), username])
    if rc != 0:
        return False, f"❌ Echec chage: {err or out}"
    return True, f"✅ Compte <code>{username}</code> renouvelé jusqu'au <b>{expiry}</b>."


def renew_ssh_account(username, days):
    if not _check_name(username) or not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    try:
        days = int(days)
    except Exception:
        return False, "❌ Duree invalide."
    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    return set_ssh_expiry(username, expiry)


def delete_ssh_account(username):
    if not _check_name(username) or not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    _run(["pkill", "-u", username])
    rc, out, err = _run(["userdel", "-r", username])
    if rc != 0:
        return False, f"❌ Echec userdel: {err or out}"
    return True, f"✅ Compte <code>{username}</code> supprimé."


def lock_ssh_account(username):
    if not _check_name(username) or not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    rc, out, err = _run(["usermod", "-L", username])
    if rc != 0:
        return False, f"❌ Echec usermod: {err or out}"
    return True, f"🔒 Compte <code>{username}</code> verrouillé."


def unlock_ssh_account(username):
    if not _check_name(username) or not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    rc, out, err = _run(["usermod", "-U", username])
    if rc != 0:
        return False, f"❌ Echec usermod: {err or out}"
    return True, f"🔓 Compte <code>{username}</code> déverrouillé."


def reset_ssh_password(username, password):
    if not _check_name(username) or not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    if not _PASS_RE.match(str(password or "")):
        return False, "❌ Mot de passe invalide (4-64 caracteres ASCII)."
    rc, out, err = _run("printf '%%s:%%s\\n' %s %s | chpasswd" % (
        shlex.quote(username), shlex.quote(str(password))))
    if rc != 0:
        return False, f"❌ Echec chpasswd: {err or out}"
    return True, f"✅ Mot de passe mis à jour pour <code>{username}</code>."


def get_ssh_usernames():
    out = subprocess.getoutput(
        "awk -F: '$3>=1000 && $1!=\"nobody\" && $7==\"/bin/false\" {print $1}' /etc/passwd"
    )
    return [u for u in out.splitlines() if NAME_RE.match(u)]


def get_ssh_account_details(username):
    if not _check_name(username) or not _user_exists(username):
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    expiry = subprocess.getoutput(
        f"chage -l {shlex.quote(username)} | grep 'Account expires' | cut -d: -f2").strip()
    status_raw = subprocess.getoutput(
        f"passwd -S {shlex.quote(username)} 2>/dev/null | awk '{{print $2}}'").strip()
    status = "🔒 Verrouillé" if status_raw == "L" else "🟢 Actif"
    sessions = subprocess.getoutput(
        f"who | grep -c '^{shlex.quote(username)} ' 2>/dev/null || echo 0").strip()
    return True, (
        f"👤 Username : <code>{username}</code>\n"
        f"📅 Expiry   : <code>{expiry}</code>\n"
        f"🔐 Statut   : {status}\n"
        f"🔗 Sessions : <b>{sessions}</b>"
    )
