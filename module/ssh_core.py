import subprocess
import json
import os
from datetime import datetime, timedelta

BRAND = "🜲 PPS TECH"

# Linux only stores password *hashes* (/etc/shadow), never the plaintext.
# To be able to re-display the exact creation format later (list ->
# view account), we keep a small local store of the plaintext password
# set at creation time. This file is root-only.
CREDS_FILE = "/etc/pps_bot/data/ssh_passwords.json"

def _load_creds():
    if not os.path.exists(CREDS_FILE):
        return {}
    try:
        with open(CREDS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}

def _save_creds(creds):
    os.makedirs(os.path.dirname(CREDS_FILE), exist_ok=True)
    with open(CREDS_FILE, "w") as f:
        json.dump(creds, f)
    os.chmod(CREDS_FILE, 0o600)

def _store_password(username, password):
    creds = _load_creds()
    creds[username] = password
    _save_creds(creds)

def _get_password(username):
    return _load_creds().get(username, "N/A")

def _forget_password(username):
    creds = _load_creds()
    if username in creds:
        del creds[username]
        _save_creds(creds)

def _run(cmd):
    result = subprocess.run(cmd, shell=True, capture_output=True, text=True)
    return result.returncode, result.stdout.strip(), result.stderr.strip()

def _format_account_block(username, password, expiry, ip, domain, slowdns_pub, ns_domain):
    return (
        f"┏━━━━━━━━━━━━━━━━━━━━━━━━━━┓\n"
        f"┃       SSH ACCOUNT DETAILS\n"
        f"┗━━━━━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"👤 Username: <code>{username}</code>\n"
        f"🔑 Password: <code>{password}</code>\n"
        f"⏳ Expiry: <code>{expiry}</code>\n"
        f"🖥️ IP: <code>{ip}</code>\n"
        f"🌐 Host: <code>{domain}</code>\n"
        f"🔌 Port SSH Direct: <code>22</code>\n"
        f"🔌 Port SSH Payload: <code>80</code>\n"
        f"🔌 Port SSH WS + TLS: <code>443</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"     SLOW DNS ACCOUNT\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🌐 Domain: <code>{domain}</code>\n"
        f"📛 NS Domain: <code>{ns_domain}</code>\n"
        f"🔌 Port DNS: <code>53</code>\n"
        f"🔥 PUB Key:\n<code>{slowdns_pub}</code>\n"
        f" ━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📡 Format UDP Custom :\n\n"
        f"<code>{ip}:1-65535@{username}:{password}</code>\n\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📋 Informations complètes :\n"
        f"Port OpenSSH     : 22\n"
        f"Port SSH Payload : 80\n"
        f"Port UDP-Custom  : 1-65535\n"
        f"Port SSH WS      : 443 (TLS) / 80 (NTLS)\n"
        f"Port SSH SSL WS  : 443\n"
        f"Port SSL/TLS     : 443\n"
        f"Port OVPN WS SSL : 443\n"
        f"Port OVPN SSL    : 443\n"
        f"Port OVPN TCP    : 1194\n"
        f"Port OVPN UDP    : 2200\n"
        f"BadVPN UDP       : 7100, 7200, 7300\n"
        f"OpenVPN WS SSL   : https://{domain}/ovpn/{domain}-ws-ssl.ovpn\n"
        f"OpenVPN SSL      : https://{domain}/ovpn/{domain}-ssl.ovpn\n"
        f"OpenVPN TCP      : https://{domain}/ovpn/{domain}-tcp.ovpn\n"
        f"OpenVPN UDP      : https://{domain}/ovpn/{domain}-udp.ovpn\n"
        f"Save Link Account: https://{domain}/ovpn/ssh-{username}.txt\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Développé par 🜲 PPS TECH.✅\n"
        f" ━━━━━━━━━━━━━━━━━━━━━━━━"
    )

def create_ssh_account(username, password, days, created_by_id=None):
    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    rc, out, err = _run(f"id {username} 2>/dev/null")
    if rc == 0:
        return False, f"❌ L'utilisateur <code>{username}</code> existe déjà."
    _run(f"useradd -e {expiry} -s /bin/false -M {username}")
    _run(f"echo '{username}:{password}' | chpasswd")
    _store_password(username, password)
    ip          = subprocess.getoutput("curl -s ifconfig.me").strip()
    domain      = subprocess.getoutput("cat /etc/xray/domain 2>/dev/null || echo 'N/A'").strip()
    slowdns_pub = subprocess.getoutput("cat /etc/slowdns/server.pub 2>/dev/null || echo 'N/A'").strip()
    ns_domain   = subprocess.getoutput("cat /etc/slowdns/nsdomain 2>/dev/null || echo 'N/A'").strip()
    return True, _format_account_block(username, password, expiry, ip, domain, slowdns_pub, ns_domain)

def renew_ssh_account(username, days):
    rc, out, err = _run(f"id {username} 2>/dev/null")
    if rc != 0:
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
    _run(f"chage -E {expiry} {username}")
    return True, f"✅ Compte <code>{username}</code> renouvelé jusqu'au <b>{expiry}</b>."

def delete_ssh_account(username):
    rc, out, err = _run(f"id {username} 2>/dev/null")
    if rc != 0:
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    _run(f"pkill -u {username} 2>/dev/null")
    _run(f"userdel -r {username} 2>/dev/null")
    _forget_password(username)
    return True, f"✅ Compte <code>{username}</code> supprimé."

def lock_ssh_account(username):
    rc, _, _ = _run(f"id {username} 2>/dev/null")
    if rc != 0:
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    _run(f"usermod -L {username}")
    return True, f"🔒 Compte <code>{username}</code> verrouillé."

def unlock_ssh_account(username):
    rc, _, _ = _run(f"id {username} 2>/dev/null")
    if rc != 0:
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    _run(f"usermod -U {username}")
    return True, f"🔓 Compte <code>{username}</code> déverrouillé."

def get_ssh_usernames():
    out = subprocess.getoutput(
        "awk -F: '$3>=1000 && $1!=\"nobody\" && $7==\"/bin/false\" {print $1}' /etc/passwd"
    )
    return [u for u in out.splitlines() if u]

def get_ssh_account_details(username):
    rc, _, _ = _run(f"id {username} 2>/dev/null")
    if rc != 0:
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    expiry     = subprocess.getoutput(f"chage -l {username} | grep 'Account expires' | cut -d: -f2").strip()
    status_raw = subprocess.getoutput(f"passwd -S {username} 2>/dev/null | awk '{{print $2}}'").strip()
    status     = "🔒 Verrouillé" if status_raw == "L" else "🟢 Actif"
    sessions   = subprocess.getoutput(f"who | grep -c '^{username} ' 2>/dev/null || echo 0").strip()
    return True, (
        f"┏━━━━━━━━━━━━━━━━━━━━━━━━━━┓\n"
        f"┃         DÉTAILS SSH \n"
        f"┗━━━━━━━━━━━━━━━━━━━━━━━━━━┛\n"
        f"👤 Username : <code>{username}</code>\n"
        f"📅 Expiry   : <code>{expiry}</code>\n"
        f"🔐 Statut   : {status}\n"
        f"🔗 Sessions : <b>{sessions}</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━━━\n"
        f"✅ Développé par 🜲 PPS TECH.✅\n"
        f" ━━━━━━━━━━━━━━━━━━━━━━━━"
    )

def get_ssh_full_details(username):
    """Reconstructs the exact same block shown when the account was
    created (SSH + SlowDNS + UDP-Custom section, password in clear),
    used by the bot's 'list accounts -> view' feature for SSH,
    SLOW DNS and UDP FAST (they all share the same underlying account)."""
    rc, _, _ = _run(f"id {username} 2>/dev/null")
    if rc != 0:
        return False, f"❌ Utilisateur <code>{username}</code> introuvable."
    expiry_raw = subprocess.getoutput(
        f"chage -l {username} 2>/dev/null | grep 'Account expires' | cut -d: -f2"
    ).strip()
    expiry      = expiry_raw if expiry_raw else "N/A"
    password    = _get_password(username)
    ip          = subprocess.getoutput("curl -s ifconfig.me").strip()
    domain      = subprocess.getoutput("cat /etc/xray/domain 2>/dev/null || echo 'N/A'").strip()
    slowdns_pub = subprocess.getoutput("cat /etc/slowdns/server.pub 2>/dev/null || echo 'N/A'").strip()
    ns_domain   = subprocess.getoutput("cat /etc/slowdns/nsdomain 2>/dev/null || echo 'N/A'").strip()
    return True, _format_account_block(username, password, expiry, ip, domain, slowdns_pub, ns_domain)