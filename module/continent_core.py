"""CONTINENT TUNNEL - logique metier commune au terminal, au panel et au bot.

Chaque action verifie les droits cote serveur, applique les quotas dans une
transaction, agit sur le moteur (SSH, ZIVPN, Xray) puis enregistre l'etat.
"""
import hmac
import json
import os
import stat
import secrets
import threading
import time
import uuid
from datetime import datetime, timedelta

import configs_core
import ports_core
import store
import xray_conf
import xray_core
from store import audit, now, parse_day, today

# Import des moteurs systeme (fail-soft : le panel peut demarrer sans systemd).
try:
    import ssh_core
except Exception:  # pragma: no cover
    ssh_core = None
try:
    import zivpn_core
except Exception:  # pragma: no cover
    zivpn_core = None

_engine_lock = threading.RLock()

_perms = {
    "owner": {"*"},
    "admin": {"accounts.manage", "accounts.view_all", "configs.view", "ports.view",
              "audit.view", "stats.view", "telegram.manage", "telegram.message",
              "backup.list"},
    "reseller": {"accounts.manage_own", "accounts.view_own", "configs.view", "ports.view",
                 "quota.view_own", "stats.view_own", "telegram.use", "subreseller.manage"},
    "sub_reseller": {"accounts.manage_own", "accounts.view_own", "configs.view", "ports.view",
                     "quota.view_own", "stats.view_own", "telegram.use"},
    "client": {"accounts.view_own", "stats.view_own"},
}

SRV_KEYS = {
    "ssh": "ssh", "zivpn": "zivpn", "udp": "udp-custom", "xray": "xray",
    "nginx": "nginx", "dropbear": "dropbear", "proxy": "proxy", "openvpn": "openvpn",
    "panel": "continentpanel", "bot": "continentbot",
}


import builtins as _builtins


class PermissionError(_builtins.PermissionError):
    pass


def can(role, perm):
    perms = _perms.get(role, set())
    return "*" in perms or perm in perms


def _require(user, perm):
    if not user or not can(user["role"], perm):
        raise PermissionError("Acces refuse.")
    if user.get("status", "active") != "active":
        raise PermissionError("Compte desactive.")
    if perm not in ("accounts.view_own",) and user.get("expires_at"):
        exp = parse_day(user["expires_at"])
        if exp and exp < datetime.now().date() and user["role"] not in ("owner", "admin"):
            raise PermissionError("Abonnement expire.")


# ---------------------------------------------------------------------------
# Authentification
# ---------------------------------------------------------------------------

def create_user(username, password, role="reseller", max_days=30, quota_days=0,
                quota_accounts=0, expires_at=None, created_by="system", parent=None):
    if not store.NAME_RE.match(username or ""):
        return False, "Nom d'utilisateur invalide (2-32 caracteres: lettres, chiffres, _ -)."
    if role not in store.ROLES:
        return False, "Role invalide."
    if not store.PW_RE.match(password or ""):
        return False, "Mot de passe invalide (4-64 caracteres ASCII)."
    if store.get_user(username):
        return False, "Cet utilisateur existe deja."
    with store.transaction() as con:
        if con.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            return False, "Cet utilisateur existe deja."
        con.execute(
            "INSERT INTO users(username,pw,role,parent,max_days,quota_days,quota_days_used,"
            "quota_accounts,expires_at,status,created_by,created_at) "
            "VALUES(?,?,?,?,?,?,0,?,?,'active',?,?)",
            (username, store.hash_password(password), role, parent, int(max_days or 0),
             int(quota_days or 0), int(quota_accounts or 0), expires_at, created_by, now()))
    audit(created_by, "system", "user_create", username, "ok", "role=%s" % role)
    return True, "Utilisateur %s cree (%s)." % (username, role)


def ensure_owner(username, password):
    if store.get_user(username):
        return False, "exists"
    return create_user(username, password, role="owner", max_days=0, quota_days=0,
                       quota_accounts=0, created_by="install")


def authenticate(username, password, ip=None):
    """Verifie identifiants + blocage par IP (5 echecs / 5 min)."""
    if ip and _login_blocked(ip):
        return False, "Trop de tentatives. Reessayez dans 5 minutes."
    u = store.get_user(str(username or ""))
    if not u or not u.get("pw", "").startswith("pbkdf2$"):
        _note_fail(ip)
        return False, "Identifiants incorrects."
    if not store.verify_password(str(password or ""), u["pw"]):
        _note_fail(ip)
        return False, "Identifiants incorrects."
    if u.get("status", "active") != "active":
        return False, "Compte desactive."
    if u.get("expires_at") and u["role"] not in ("owner", "admin"):
        exp = parse_day(u["expires_at"])
        if exp and exp < datetime.now().date():
            return False, "Abonnement expire."
    _clear_fail(ip)
    return True, u


_fails = {}
_fails_lock = threading.Lock()


def _login_blocked(ip):
    if not ip:
        return False
    with _fails_lock:
        rec = _fails.get(ip)
        if not rec:
            return False
        if time.time() - rec["t"] > 300:
            _fails.pop(ip, None)
            return False
        return rec["n"] >= 5


def _note_fail(ip):
    if not ip:
        return
    with _fails_lock:
        rec = _fails.get(ip)
        if not rec or time.time() - rec["t"] > 300:
            _fails[ip] = {"n": 1, "t": time.time()}
        else:
            rec["n"] += 1


def _clear_fail(ip):
    if ip:
        with _fails_lock:
            _fails.pop(ip, None)


def change_password(username, old_password, new_password):
    u = store.get_user(username)
    if not u:
        return False, "Utilisateur introuvable."
    if old_password is not None and not store.verify_password(old_password, u["pw"]):
        return False, "Ancien mot de passe incorrect."
    if not store.PW_RE.match(new_password or ""):
        return False, "Mot de passe invalide (4-64 caracteres ASCII)."
    with store.transaction() as con:
        con.execute("UPDATE users SET pw=? WHERE username=?",
                    (store.hash_password(new_password), username))
    audit(username, u["role"], "password_change", username, "ok")
    return True, "Mot de passe modifie."


# ---------------------------------------------------------------------------
# Utilisateurs du panel (owner)
# ---------------------------------------------------------------------------

def list_panel_users(actor):
    _owner(actor)
    rows = store.list_users()
    out = []
    for r in rows:
        q = store.quota_summary(r["username"])
        out.append({
            "username": r["username"], "role": r["role"], "parent": r["parent"],
            "max_days": r["max_days"], "status": r["status"],
            "expires_at": r["expires_at"], "created_at": r["created_at"],
            "created_by": r["created_by"], "quota": q,
        })
    return True, out


def _owner(actor):
    if actor["role"] != "owner":
        raise PermissionError("Reserve au proprietaire.")


def admin_create_user(actor, data):
    _owner(actor)
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    role = str(data.get("role", "reseller"))
    if role not in ("owner", "admin", "reseller", "sub_reseller", "client"):
        return False, "Role invalide."
    try:
        max_days = int(data.get("max_days") or 30)
        quota_days = int(data.get("quota_days") or 0)
        quota_accounts = int(data.get("quota_accounts") or 0)
    except Exception:
        return False, "Valeurs numériques invalides."
    if max_days < 0 or quota_days < 0 or quota_accounts < 0:
        return False, "Les quotas ne peuvent pas etre negatifs."
    expires_at = data.get("expires_at") or None
    if expires_at:
        if not parse_day(expires_at):
            return False, "Date d'expiration invalide (AAAA-MM-JJ)."
        expires_at = str(expires_at)[:10]
    parent = data.get("parent") or None
    if parent and not store.get_user(parent):
        return False, "Parent introuvable."
    return create_user(username, password, role=role, max_days=max_days,
                       quota_days=quota_days, quota_accounts=quota_accounts,
                       expires_at=expires_at, created_by=actor["username"], parent=parent)


def _scoped_target(actor, target_name):
    """Verifie qu'un acteur peut agir sur un utilisateur cible."""
    if actor["role"] == "owner":
        return True
    target = store.get_user(target_name)
    if not target:
        return False
    if actor["role"] == "reseller" and target.get("parent") == actor["username"]:
        return True
    return False


def admin_update_user(actor, target_name, data):
    target = store.get_user(target_name)
    if not target:
        return False, "Utilisateur introuvable."
    if not _scoped_target(actor, target_name):
        raise PermissionError("Acces refuse.")
    if target_name == actor["username"] and actor["role"] != "owner":
        raise PermissionError("Vous ne pouvez pas modifier vos propres droits ou quotas.")
    updates = {}
    if "role" in data:
        if actor["role"] != "owner":
            return False, "Seul le proprietaire peut changer un role."
        if data["role"] not in store.ROLES:
            return False, "Role invalide."
        updates["role"] = data["role"]
    for key in ("max_days", "quota_days", "quota_accounts"):
        if key in data and data[key] not in (None, ""):
            try:
                val = int(data[key])
            except Exception:
                return False, "Valeur numerique invalide."
            if val < 0:
                return False, "Les quotas ne peuvent pas etre negatifs."
            if key == "quota_days" and val < int(target["quota_days_used"] or 0):
                return False, "Quota inferieur aja deja distribue (%d jours)." % target["quota_days_used"]
            updates[key] = val
    if "expires_at" in data:
        if data["expires_at"]:
            if not parse_day(data["expires_at"]):
                return False, "Date invalide."
            updates["expires_at"] = str(data["expires_at"])[:10]
        else:
            updates["expires_at"] = None
    if "status" in data:
        if data["status"] not in ("active", "disabled"):
            return False, "Statut invalide."
        updates["status"] = data["status"]
    if "password" in data and data["password"]:
        if not store.PW_RE.match(data["password"]):
            return False, "Mot de passe invalide."
        updates["pw"] = store.hash_password(data["password"])
    if not updates:
        return False, "Aucune modification."
    cols = ", ".join("%s=?" % k for k in updates)
    with store.transaction() as con:
        con.execute("UPDATE users SET %s WHERE username=?" % cols,
                    list(updates.values()) + [target_name])
    audit(actor["username"], actor["role"], "user_update", target_name, "ok",
          ",".join(sorted(updates.keys())))
    return True, "Utilisateur %s mis a jour." % target_name


def admin_delete_user(actor, target_name):
    if target_name == actor["username"]:
        return False, "Impossible de supprimer son propre compte."
    target = store.get_user(target_name)
    if not target:
        return False, "Utilisateur introuvable."
    if not _scoped_target(actor, target_name):
        raise PermissionError("Acces refuse.")
    if actor["role"] != "owner" and target["role"] not in ("sub_reseller", "client"):
        raise PermissionError("Acces refuse.")
    if target["role"] == "owner":
        owners = store.query("SELECT username FROM users WHERE role='owner'")
        if len(owners) <= 1:
            return False, "Il faut garder au moins un proprietaire."
    with store.transaction() as con:
        con.execute("DELETE FROM users WHERE username=?", (target_name,))
        if target["role"] in ("owner", "admin"):
            pass
    audit(actor["username"], actor["role"], "user_delete", target_name, "ok")
    return True, "Utilisateur %s supprime." % target_name


def reseller_create_sub(actor, data):
    """Un revendeur peut creer un sous-revendeur dans la limite de son quota."""
    if actor["role"] == "owner":
        return admin_create_user(actor, dict(data, role="sub_reseller"))
    if actor["role"] != "reseller":
        raise PermissionError("Reserve aux revendeurs.")
    _require(actor, "subreseller.manage")
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", ""))
    try:
        quota_days = int(data.get("quota_days") or 0)
        quota_accounts = int(data.get("quota_accounts") or 0)
        max_days = int(data.get("max_days") or 7)
    except Exception:
        return False, "Valeurs invalides."
    if quota_days <= 0 or quota_accounts < 0 or max_days <= 0:
        return False, "Quota invalide."
    with store.transaction() as con:
        cur = con.execute("SELECT * FROM users WHERE username=?", (actor["username"],)).fetchone()
        if not cur:
            return False, "Parent introuvable."
        qd = int(cur["quota_days"] or 0)
        used = int(cur["quota_days_used"] or 0)
        if cur["role"] != "owner" and quota_days > max(0, qd - used):
            return False, "Quota insuffisant: il reste %d jour(s)." % max(0, qd - used)
        if con.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            return False, "Cet utilisateur existe deja."
        if not store.NAME_RE.match(username) or not store.PW_RE.match(password):
            return False, "Nom ou mot de passe invalide."
        if cur["role"] != "owner":
            con.execute("UPDATE users SET quota_days_used=quota_days_used+? WHERE username=?",
                        (quota_days, actor["username"]))
        con.execute(
            "INSERT INTO users(username,pw,role,parent,max_days,quota_days,quota_days_used,"
            "quota_accounts,expires_at,status,created_by,created_at) "
            "VALUES(?,?,'sub_reseller',?,?,?,0,?,?,'active',?,?)",
            (username, store.hash_password(password), actor["username"], max_days, quota_days,
             quota_accounts, data.get("expires_at") or None, actor["username"], now()))
    audit(actor["username"], actor["role"], "subreseller_create", username, "ok")
    return True, "Sous-revendeur %s cree." % username


# ---------------------------------------------------------------------------
# Comptes clients : creation / liste / details / renouvellement / suspension
# ---------------------------------------------------------------------------

def _scope_owner(actor):
    return actor["username"] if actor["role"] not in ("owner", "admin") else None


def _check_owner(actor, client):
    if actor["role"] in ("owner", "admin"):
        return True
    return client.get("created_by") == actor["username"]


def _effective_status(client):
    if client.get("status") != "active":
        return client.get("status", "suspended")
    exp = parse_day(client.get("expiry"))
    if exp and exp < datetime.now().date():
        return "expired"
    return "active"


def _find_target(actor, proto, username, config_id=None):
    if proto not in store.ALL_PROTOS:
        return None
    rows = store.find_account_any(username, proto)
    if config_id:
        rows = [r for r in rows if r["config_id"] == int(config_id)]
    if not rows:
        return None
    for r in rows:
        if _check_owner(actor, r):
            return r
    raise PermissionError("Ce compte ne vous appartient pas.")


def _reserve_quota(actor, days=None, new_account=False):
    """Reserve quota de facon atomique. Retourne (ok, message)."""
    if actor["role"] in ("owner", "admin"):
        return True, ""
    if not can(actor["role"], "accounts.manage_own"):
        return False, "Acces refuse."
    with store.transaction() as con:
        row = con.execute("SELECT * FROM users WHERE username=?", (actor["username"],)).fetchone()
        if not row:
            return False, "Utilisateur introuvable."
        if row["status"] != "active":
            return False, "Compte desactive."
        if row["expires_at"]:
            exp = parse_day(row["expires_at"])
            if exp and exp < datetime.now().date():
                return False, "Abonnement expire."
        if days is not None:
            max_days = int(row["max_days"] or 0)
            if max_days and days > max_days:
                return False, "Duree refusee: maximum %d jour(s)." % max_days
            qd = int(row["quota_days"] or 0)
            used = int(row["quota_days_used"] or 0)
            if days > max(0, qd - used):
                return False, "Quota insuffisant: il reste %d jour(s)." % max(0, qd - used)
        if new_account:
            qa = int(row["quota_accounts"] or 0)
            if qa:
                cur = con.execute(
                    "SELECT COUNT(*) FROM clients WHERE created_by=? AND status!='deleted'",
                    (actor["username"],)).fetchone()[0]
                if cur >= qa:
                    return False, "Quota de comptes atteint (%d)." % qa
        if days is not None:
            con.execute("UPDATE users SET quota_days_used=quota_days_used+? WHERE username=?",
                        (days, actor["username"]))
    return True, ""


def _refund_quota(actor, days):
    if actor["role"] in ("owner", "admin") or not days:
        return
    with store.transaction() as con:
        con.execute(
            "UPDATE users SET quota_days_used=MAX(0, quota_days_used-?) WHERE username=?",
            (int(days), actor["username"]))


def _sync_system_accounts():
    """Importe les comptes SSH/ZIVPN presents dans le systeme mais absents de la base."""
    if os.environ.get("CONTINENT_NO_SYNC", "0") == "1":
        return
    if store.NO_RESTART or os.name == "nt":
        return
    try:
        if ssh_core:
            for u in ssh_core.get_ssh_usernames():
                if store.query_one("SELECT 1 FROM clients WHERE proto='ssh' AND username=?", (u,)):
                    continue
                ok, det = ssh_core.get_ssh_account_details(u)
                exp = today()
                if ok:
                    for line in str(det).splitlines():
                        if "Expiry" in line:
                            cand = line.split(":")[-1].strip()
                            if parse_day(cand):
                                exp = cand[:10]
                with store.transaction() as con:
                    con.execute(
                        "INSERT OR IGNORE INTO clients(proto,username,config_id,secret,expiry,"
                        "status,granted_days,created_by,created_at) VALUES('ssh',?,NULL,NULL,?,"
                        "'active',0,'system',?)", (u, exp, now()))
        if zivpn_core:
            for u, info in zivpn_core._load_users().items():
                if store.query_one("SELECT 1 FROM clients WHERE proto='zivpn' AND username=?", (u,)):
                    continue
                with store.transaction() as con:
                    con.execute(
                        "INSERT OR IGNORE INTO clients(proto,username,config_id,secret,expiry,"
                        "status,granted_days,created_by,created_at) VALUES('zivpn',?,NULL,NULL,?,"
                        "'active',0,'system',?)", (u, info.get("expiry") or today(), now()))
    except Exception:
        pass


def list_accounts(actor, proto=None, search=None, status=None, config_id=None):
    if actor["role"] not in ("owner", "admin", "reseller", "sub_reseller", "client"):
        raise PermissionError("Acces refuse.")
    if actor["role"] == "client":
        _require(actor, "accounts.view_own")
    owner = _scope_owner(actor)
    rows = store.list_clients(proto=proto, owner=owner, search=search)
    cfgs = {c["id"]: c for c in store.query("SELECT * FROM configs")}
    out = []
    for r in rows:
        eff = _effective_status(r)
        if status and eff != status:
            continue
        if config_id and r["config_id"] != int(config_id):
            continue
        cfg = cfgs.get(r["config_id"])
        out.append({
            "id": r["id"], "proto": r["proto"], "username": r["username"],
            "config_id": r["config_id"], "config_name": cfg["name"] if cfg else None,
            "expiry": r["expiry"], "status": eff, "stored_status": r["status"],
            "quota_bytes": r["quota_bytes"], "used_bytes": r["used_bytes"],
            "granted_days": r["granted_days"], "created_by": r["created_by"],
            "created_at": r["created_at"], "note": r["note"],
            "remaining_days": max(0, ((parse_day(r["expiry"]) or datetime.now().date())
                                      - datetime.now().date()).days),
        })
    return True, out


def account_detail(actor, proto, username, config_id=None):
    c = _find_target(actor, proto, username, config_id)
    if not c:
        # Comptes systeme pas encore synchronises.
        _sync_system_accounts()
        c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    cfg = store.query_one("SELECT * FROM configs WHERE id=?", (c["config_id"],)) if c["config_id"] else None
    out = {
        "id": c["id"], "proto": proto, "username": username,
        "config_id": c["config_id"], "config_name": cfg["name"] if cfg else None,
        "expiry": c["expiry"], "status": _effective_status(c),
        "quota_bytes": c["quota_bytes"], "used_bytes": c["used_bytes"],
        "granted_days": c["granted_days"], "created_by": c["created_by"],
        "created_at": c["created_at"], "note": c["note"],
        "remaining_days": max(0, ((parse_day(c["expiry"]) or datetime.now().date())
                                  - datetime.now().date()).days),
    }
    if cfg:
        out["config"] = {
            "name": cfg["name"], "protocol": cfg["protocol"], "transport": cfg["transport"],
            "security": cfg["security"], "path": cfg["path"], "port": cfg["port"],
            "expose": cfg["expose"], "public_port": cfg["public_port"],
        }
        if cfg["protocol"] in ("tunnel",):
            out["links"] = {}
        else:
            # Le secret n'est revele qu'au proprietaire/admin ou au createur.
            if actor["role"] in ("owner", "admin") or c["created_by"] == actor["username"]:
                out["links"] = xray_conf.build_links(cfg, c)
            else:
                out["links"] = {}
        out["connection"] = configs_core.describe_applied(cfg)
    else:
        out["connection"] = _system_connection(proto)
        out["links"] = {}
    if proto == "ssh":
        out["note_secret"] = "Mot de passe SSH non stocke (hash systeme uniquement)."
    return True, out


def _system_connection(proto):
    if proto == "ssh":
        return "OpenSSH 22/tcp, Dropbear 109/143, WS 80/443, Stunnel 447/777/442"
    if proto == "zivpn":
        return "ZIVPN UDP 5667"
    if proto == "udp":
        return "UDP Custom 36712 (identifiants SSH)"
    return ""


def create_account(actor, proto, username, days, password=None, config_id=None,
                   quota_bytes=0, note=""):
    if proto not in store.ALL_PROTOS:
        return False, "Protocole inconnu."
    if proto in store.XRAY_CONFIG_ONLY:
        return False, "Le protocole %s n'utilise pas de comptes (configuration seulement)." % proto
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    username = str(username or "").strip()
    if not store.NAME_RE.match(username):
        return False, "Nom d'utilisateur invalide (2-32 caracteres: lettres, chiffres, _ -)."
    try:
        days = int(days)
    except Exception:
        return False, "Duree invalide."
    if days < 1 or days > 3650:
        return False, "Duree invalide (1 a 3650 jours)."
    try:
        quota_bytes = max(0, int(quota_bytes or 0))
    except Exception:
        return False, "Quota de trafic invalide."
    if proto in ("ssh", "udp", "zivpn"):
        password = str(password or "").strip()
        if not password:
            password = secrets.token_urlsafe(8)[:12]
        if not store.PW_RE.match(password):
            return False, "Mot de passe invalide (4-64 caracteres ASCII)."
    if store.find_account(username, proto, int(config_id) if config_id else None) \
            if config_id else store.find_account(username, proto):
        return False, "Ce compte existe deja pour ce protocole."
    ok, msg = _reserve_quota(actor, days=days, new_account=True)
    if not ok:
        return False, msg
    created = False
    try:
        with _engine_lock:
            if proto == "ssh":
                if not ssh_core:
                    raise RuntimeError("Module SSH indisponible.")
                ok_e, res = ssh_core.create_ssh_account(username, password, days,
                                                        created_by_id=actor["username"])
                if not ok_e:
                    _refund_quota(actor, days)
                    return False, _plain(res)
                expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
                with store.transaction() as con:
                    con.execute(
                        "INSERT INTO clients(proto,username,config_id,secret,expiry,status,"
                        "quota_bytes,used_bytes,granted_days,created_by,created_at,note) "
                        "VALUES('ssh',?,NULL,NULL,?,?,?,0,?,?,?,?)",
                        (username, expiry, "active", quota_bytes, days, actor["username"], now(), note))
                created = True
                detail = {"message": "Compte SSH cree.", "username": username,
                          "password": password, "expiry": expiry, "proto": "ssh"}
            elif proto == "udp":
                if not ssh_core:
                    raise RuntimeError("Module SSH indisponible.")
                ok_e, res = ssh_core.create_ssh_account(username, password, days,
                                                        created_by_id=actor["username"])
                if not ok_e:
                    _refund_quota(actor, days)
                    return False, _plain(res)
                expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
                with store.transaction() as con:
                    con.execute(
                        "INSERT INTO clients(proto,username,config_id,secret,expiry,status,"
                        "quota_bytes,used_bytes,granted_days,created_by,created_at,note) "
                        "VALUES('udp',?,NULL,NULL,?,?,?,0,?,?,?,?)",
                        (username, expiry, "active", quota_bytes, days, actor["username"], now(), note))
                created = True
                detail = {"message": "Compte UDP Custom cree.", "username": username,
                          "password": password, "expiry": expiry, "proto": "udp"}
            elif proto == "zivpn":
                if not zivpn_core:
                    raise RuntimeError("Module ZIVPN indisponible.")
                ok_e, res = zivpn_core.create_zivpn_account(username, password, days,
                                                            created_by_id=actor["username"])
                if not ok_e:
                    _refund_quota(actor, days)
                    return False, _plain(res)
                expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d")
                with store.transaction() as con:
                    con.execute(
                        "INSERT INTO clients(proto,username,config_id,secret,expiry,status,"
                        "quota_bytes,used_bytes,granted_days,created_by,created_at,note) "
                        "VALUES('zivpn',?,NULL,NULL,?,?,?,0,?,?,?,?)",
                        (username, expiry, "active", quota_bytes, days, actor["username"], now(), note))
                created = True
                detail = {"message": "Compte ZIVPN cree.", "username": username,
                          "password": password, "expiry": expiry, "proto": "zivpn"}
            else:
                ok_e, res = xray_core.create_account(proto, username, days, config_id=config_id,
                                                     created_by=actor["username"],
                                                     quota_bytes=quota_bytes, note=note)
                if not ok_e:
                    _refund_quota(actor, days)
                    return False, _plain(res)
                created = True
                c = store.find_account(username, proto, int(config_id) if config_id else None) \
                    or store.find_account(username, proto)
                if config_id and c and not store.find_account(username, proto, int(config_id)):
                    c = None
                if not c:
                    # Retrouve le compte sur la configuration choisie par le moteur.
                    rows = store.query(
                        "SELECT * FROM clients WHERE proto=? AND username=? ORDER BY id DESC",
                        (proto, username))
                    c = rows[0] if rows else None
                detail = {"message": res, "username": username, "proto": proto,
                          "expiry": c["expiry"] if c else None,
                          "config_id": c["config_id"] if c else None}
                if c:
                    okd, d = account_detail(actor, proto, username, c["config_id"])
                    if okd:
                        detail["links"] = d.get("links", {})
                        detail["detail"] = d
    except PermissionError:
        raise
    except Exception as exc:
        if created:
            try:
                _delete_engine_only(proto, username, password, config_id)
            except Exception:
                pass
        _refund_quota(actor, days)
        return False, "Echec du moteur: %s" % exc
    if not created:
        _refund_quota(actor, days)
        return False, "Echec de creation."
    audit(actor["username"], actor["role"], "account_create", "%s/%s" % (proto, username),
          "ok", "jours=%d" % days)
    return True, detail


def _delete_engine_only(proto, username, password=None, config_id=None):
    if proto in ("ssh", "udp") and ssh_core:
        ssh_core.delete_ssh_account(username)
    elif proto == "zivpn" and zivpn_core:
        zivpn_core.delete_zivpn_account(username)
    elif proto in store.XRAY_PROTOS:
        xray_core.delete_account(proto, username, config_id)


def renew_account(actor, proto, username, days, config_id=None):
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    try:
        days = int(days)
    except Exception:
        return False, "Duree invalide."
    if days < 1 or days > 3650:
        return False, "Duree invalide."
    ok, msg = _reserve_quota(actor, days=days, new_account=False)
    if not ok:
        return False, msg
    with _engine_lock:
        if proto in ("ssh", "udp"):
            if not ssh_core:
                _refund_quota(actor, days)
                return False, "Module SSH indisponible."
            # Calcule la nouvelle date depuis l'expiration actuelle (dans le futur).
            base = parse_day(c["expiry"]) or datetime.now().date()
            start = max(base, datetime.now().date())
            newexp = (datetime.combine(start, datetime.min.time()) + timedelta(days=days)).strftime("%Y-%m-%d")
            ok_e, res = ssh_core.set_ssh_expiry(username, newexp)
            if not ok_e:
                _refund_quota(actor, days)
                return False, _plain(res)
            if c.get("status") == "expired":
                ssh_core.unlock_ssh_account(username)
            with store.transaction() as con:
                con.execute("UPDATE clients SET expiry=?, granted_days=granted_days+?, "
                            "status=CASE WHEN status='expired' THEN 'active' ELSE status END "
                            "WHERE id=?", (newexp, days, c["id"]))
            out = "Compte %s renouvele jusqu'au %s." % (username, newexp)
        elif proto == "zivpn":
            if not zivpn_core:
                _refund_quota(actor, days)
                return False, "Module ZIVPN indisponible."
            base = parse_day(c["expiry"]) or datetime.now().date()
            start = max(base, datetime.now().date())
            newexp = (datetime.combine(start, datetime.min.time()) + timedelta(days=days)).strftime("%Y-%m-%d")
            ok_e, res = zivpn_core.set_zivpn_expiry(username, newexp)
            if not ok_e:
                _refund_quota(actor, days)
                return False, _plain(res)
            if c.get("status") == "expired":
                zivpn_core.resume_zivpn_account(username)
            with store.transaction() as con:
                con.execute("UPDATE clients SET expiry=?, granted_days=granted_days+?, "
                            "status=CASE WHEN status='expired' THEN 'active' ELSE status END "
                            "WHERE id=?", (newexp, days, c["id"]))
            out = "Compte %s renouvele jusqu'au %s." % (username, newexp)
        else:
            ok_e, res = xray_core.renew_account(proto, username, days, c["config_id"])
            if not ok_e:
                _refund_quota(actor, days)
                return False, _plain(res)
            if c.get("status") == "expired":
                ok_r, res_r = xray_core.resume_account(proto, username, c["config_id"])
                if not ok_r:
                    _refund_quota(actor, days)
                    return False, _plain(res_r)
                with store.transaction() as con:
                    con.execute("UPDATE clients SET status='active' WHERE id=?", (c["id"],))
            out = _plain(res)
    audit(actor["username"], actor["role"], "account_renew", "%s/%s" % (proto, username),
          "ok", "+%dj" % days)
    return True, out


def delete_account(actor, proto, username, config_id=None):
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    with _engine_lock:
        if proto in ("ssh", "udp"):
            # Un compte SSH et UDP partagent le meme utilisateur systeme.
            other = store.query_one(
                "SELECT 1 FROM clients WHERE username=? AND proto IN ('ssh','udp') AND id!=?",
                (username, c["id"]))
            if not other and ssh_core:
                ok_e, res = ssh_core.delete_ssh_account(username)
                if not ok_e:
                    return False, _plain(res)
        elif proto == "zivpn":
            if zivpn_core:
                ok_e, res = zivpn_core.delete_zivpn_account(username)
                if not ok_e:
                    return False, _plain(res)
        else:
            ok_e, res = xray_core.delete_account(proto, username, c["config_id"])
            if not ok_e:
                return False, _plain(res)
        with store.transaction() as con:
            if config_id or proto in store.XRAY_PROTOS:
                con.execute("DELETE FROM clients WHERE id=?", (c["id"],))
            else:
                con.execute("DELETE FROM clients WHERE id=?", (c["id"],))
    audit(actor["username"], actor["role"], "account_delete", "%s/%s" % (proto, username), "ok")
    return True, "Compte %s (%s) supprime." % (username, proto)


def suspend_account(actor, proto, username, config_id=None, reason=""):
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    if c["status"] == "suspended":
        return True, "Compte deja suspendu."
    with _engine_lock:
        if proto in ("ssh", "udp"):
            if not ssh_core:
                return False, "Module SSH indisponible."
            ok_e, res = ssh_core.lock_ssh_account(username)
            if not ok_e:
                return False, _plain(res)
        elif proto == "zivpn":
            if not zivpn_core or not hasattr(zivpn_core, "suspend_zivpn_account"):
                return False, "Suspension ZIVPN indisponible."
            ok_e, res = zivpn_core.suspend_zivpn_account(username)
            if not ok_e:
                return False, _plain(res)
        else:
            ok_e, res = xray_core.suspend_account(proto, username, c["config_id"], reason)
            if not ok_e:
                return False, _plain(res)
        if proto in ("ssh", "udp", "zivpn"):
            with store.transaction() as con:
                con.execute("UPDATE clients SET status='suspended' WHERE id=?", (c["id"],))
                if proto in ("ssh", "udp"):
                    con.execute("UPDATE clients SET status='suspended' WHERE username=? "
                                "AND proto IN ('ssh','udp')", (username,))
    audit(actor["username"], actor["role"], "account_suspend", "%s/%s" % (proto, username), "ok", reason)
    return True, "Compte %s suspendu." % username


def resume_account(actor, proto, username, config_id=None):
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    exp = parse_day(c["expiry"])
    if exp and exp < datetime.now().date():
        return False, "Compte expire : renouvelez-le avant de le reactiver."
    with _engine_lock:
        if proto in ("ssh", "udp"):
            if not ssh_core:
                return False, "Module SSH indisponible."
            ok_e, res = ssh_core.unlock_ssh_account(username)
            if not ok_e:
                return False, _plain(res)
        elif proto == "zivpn":
            if not zivpn_core or not hasattr(zivpn_core, "resume_zivpn_account"):
                return False, "Reactivation ZIVPN indisponible."
            ok_e, res = zivpn_core.resume_zivpn_account(username)
            if not ok_e:
                return False, _plain(res)
        else:
            ok_e, res = xray_core.resume_account(proto, username, c["config_id"])
            if not ok_e:
                return False, _plain(res)
        if proto in ("ssh", "udp", "zivpn"):
            with store.transaction() as con:
                con.execute("UPDATE clients SET status='active' WHERE id=?", (c["id"],))
                if proto in ("ssh", "udp"):
                    con.execute("UPDATE clients SET status='active' WHERE username=? "
                                "AND proto IN ('ssh','udp')", (username,))
    audit(actor["username"], actor["role"], "account_resume", "%s/%s" % (proto, username), "ok")
    return True, "Compte %s reactive." % username


def set_account_quota(actor, proto, username, quota_bytes, config_id=None):
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    try:
        quota_bytes = int(quota_bytes)
    except Exception:
        return False, "Quota invalide."
    if quota_bytes < 0:
        return False, "Le quota ne peut pas etre negatif."
    with store.transaction() as con:
        con.execute("UPDATE clients SET quota_bytes=? WHERE id=?", (quota_bytes, c["id"]))
    audit(actor["username"], actor["role"], "account_quota", "%s/%s" % (proto, username), "ok",
          "quota=%d" % quota_bytes)
    return True, "Quota de %s mis a jour." % username


def reset_account_password(actor, proto, username, new_password, config_id=None):
    """Change le mot de passe d'un compte SSH/ZIVPN (le hash systeme est mis a jour)."""
    _require(actor, "accounts.manage" if actor["role"] in ("owner", "admin") else "accounts.manage_own")
    if proto not in ("ssh", "udp", "zivpn"):
        return False, "Ce protocole utilise des identifiants non modifiables ici."
    if not store.PW_RE.match(new_password or ""):
        return False, "Mot de passe invalide (4-64 caracteres ASCII)."
    c = _find_target(actor, proto, username, config_id)
    if not c:
        return False, "Compte introuvable."
    with _engine_lock:
        if proto in ("ssh", "udp"):
            ok_e, res = ssh_core.reset_ssh_password(username, new_password)
        else:
            ok_e, res = zivpn_core.reset_zivpn_password(username, new_password)
    if not ok_e:
        return False, _plain(res)
    audit(actor["username"], actor["role"], "account_password", "%s/%s" % (proto, username), "ok")
    return True, "Mot de passe de %s modifie." % username


def cleanup_expired(actor_name="system"):
    """Suspend les comptes expires cote moteur (statut 'expired') sans les detruire.

    Les comptes restent en base et peuvent etre renouveles/reactivees ensuite.
    """
    expired = []
    rows = store.query("SELECT * FROM clients WHERE status='active'")
    for r in rows:
        exp = parse_day(r["expiry"])
        if not exp or exp >= datetime.now().date():
            continue
        try:
            with _engine_lock:
                if r["proto"] in ("ssh", "udp"):
                    if ssh_core:
                        ssh_core.lock_ssh_account(r["username"])
                elif r["proto"] == "zivpn":
                    if zivpn_core:
                        zivpn_core.suspend_zivpn_account(r["username"])
                elif r["proto"] in store.XRAY_PROTOS:
                    xray_core.suspend_account(r["proto"], r["username"], r["config_id"], "(expire)")
                with store.transaction() as con:
                    con.execute("UPDATE clients SET status='expired' WHERE id=?", (r["id"],))
            expired.append("%s/%s" % (r["proto"], r["username"]))
        except Exception:
            continue
    if expired:
        audit(actor_name, "system", "accounts_expired", ",".join(expired)[:200], "ok")
    return expired


def refresh_traffic():
    suspended = xray_core.refresh_traffic()
    return suspended


# ---------------------------------------------------------------------------
# Configurations, ports, services, statistiques
# ---------------------------------------------------------------------------

def list_configs(actor):
    _require(actor, "configs.view")
    return True, configs_core.list_configs()


def config_save(actor, data):
    _require(actor, "*")
    cid = data.get("id")
    if cid:
        return configs_core.update_config(cid, data, actor=actor["username"], role=actor["role"])
    return configs_core.create_config(data, actor=actor["username"], role=actor["role"])


def config_set_path(actor, cid, path):
    _require(actor, "*")
    ok, msg = configs_core.set_path(cid, path, actor=actor["username"], role=actor["role"])
    return ok, msg


def config_toggle(actor, cid, enabled):
    _require(actor, "*")
    return configs_core.toggle_config(cid, enabled, actor=actor["username"], role=actor["role"])


def config_delete(actor, cid, force=False):
    _require(actor, "*")
    return configs_core.delete_config(cid, force=force, actor=actor["username"], role=actor["role"])


def port_matrix(actor):
    _require(actor, "ports.view")
    rows = ports_core.port_table()
    rules = ports_core.firewall_rules()
    return True, {"ports": rows, "firewall": rules,
                  "dropbear_ports": ports_core.dropbear_ports(),
                  "base": store.BASE_PORTS, "listening_check": os.name != "nt"}


def protocol_catalog():
    return {
        "protocols": {p: {"kind": ("xray" if p in store.XRAY_PROTOS else
                                   "config" if p in store.XRAY_CONFIG_ONLY else "system")}
                      for p in store.ALL_PROTOS},
        "matrix": store.XRAY_MATRIX,
        "transports": ["raw", "xhttp", "xdrive", "mkcp", "grpc", "websocket",
                       "httpupgrade", "hysteria", "masque", "none"],
        "securities": ["none", "tls", "reality"],
        "xray_protocols": list(store.XRAY_PROTOS),
        "config_only": list(store.XRAY_CONFIG_ONLY),
        "system_protocols": list(store.SYS_PROTOS),
    }


def set_dropbear_ports(actor, ports_raw):
    """Change les ports Dropbear sans jamais toucher au port 22 d'OpenSSH."""
    _require(actor, "*")
    if isinstance(ports_raw, str):
        parts = [p.strip() for p in ports_raw.replace(" ", ",").split(",") if p.strip()]
    else:
        parts = list(ports_raw or [])
    ports = []
    for part in parts:
        try:
            p = int(part)
        except Exception:
            return False, "Port invalide: %s" % part
        if not (1 <= p <= 65535):
            return False, "Port hors plage: %d" % p
        if p == 22:
            return False, "Le port 22 est reserve a OpenSSH : Dropbear ne peut pas l'utiliser."
        if p in ports:
            return False, "Port Dropbear en double: %d" % p
        ports.append(p)
    if not ports:
        return False, "Au moins un port Dropbear est requis."
    for p in ports:
        conflicts = [c for c in ports_core.find_conflicts(p, "tcp", "0.0.0.0")
                     if c["service"] != "Dropbear"]
        if conflicts:
            names = ", ".join("%s (%d/%s)" % (c["service"], c["port"], c["proto"])
                              for c in conflicts)
            return False, "Conflit sur le port %d/tcp: %s. Choisissez une autre valeur." % (p, names)
    first, extra = ports[0], ports[1:]
    store.set_setting("dropbear_ports", ",".join(str(x) for x in ports))
    if not store.NO_RESTART and os.name != "nt" and os.path.exists("/etc/default/dropbear"):
        try:
            content = "NO_START=0\nDROPBEAR_PORT=%d\nDROPBEAR_EXTRA_ARGS=\"%s\"\n" % (
                first, " ".join("-p %d" % x for x in extra))
            with open("/etc/default/dropbear", "w") as f:
                f.write(content)
            import subprocess
            subprocess.run(["systemctl", "restart", "dropbear"], capture_output=True)
        except Exception as exc:
            return False, "Ports enregistres mais redemarrage Dropbear echoue: %s" % exc
    audit(actor["username"], actor["role"], "dropbear_ports", ",".join(map(str, ports)), "ok")
    return True, "Ports Dropbear appliques: %s (OpenSSH conserve le port 22)." % (
        ", ".join(map(str, ports)))


def sync_domain_setting():
    """Synchronise le domaine entre la base et /etc/xray/domain.

    Source de verite : settings.domain. Si elle est vide, on reprend le domaine
    deja enregistre par l'installation (/etc/xray/domain ou /root/domain).
    Retourne le domaine effectif (ou "").
    """
    dom = (store.get_setting("domain", "") or "").strip().lower()
    if dom and not re_domain(dom):
        dom = ""
    if not dom:
        for path in ("/etc/xray/domain", "/root/domain"):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    cand = f.read().strip().lower()
            except OSError:
                continue
            if cand and re_domain(cand):
                dom = cand
                store.set_setting("domain", dom)
                break
    if dom and not store.NO_RESTART and os.name != "nt":
        try:
            os.makedirs("/etc/xray", exist_ok=True)
            cur = ""
            if os.path.exists("/etc/xray/domain"):
                with open("/etc/xray/domain", "r", encoding="utf-8") as f:
                    cur = f.read().strip()
            if cur != dom:
                with open("/etc/xray/domain", "w", encoding="utf-8") as f:
                    f.write(dom + "\n")
        except OSError:
            pass
    return dom


def set_domain(actor, domain):
    _require(actor, "*")
    domain = str(domain or "").strip().lower()
    if not re_domain(domain):
        return False, "Domaine invalide."
    store.set_setting("domain", domain)
    if not store.NO_RESTART and os.name != "nt":
        try:
            os.makedirs("/etc/xray", exist_ok=True)
            with open("/etc/xray/domain", "w", encoding="utf-8") as f:
                f.write(domain + "\n")
        except Exception:
            pass
        nginx_conf = "/etc/nginx/nginx.conf"
        if os.path.exists(nginx_conf):
            try:
                import re as _re
                with open(nginx_conf, "r", encoding="utf-8") as f:
                    conf = f.read()
                new_conf, n = _re.subn(
                    r"(?m)^(\s*server_name\s+)[^;]+;",
                    lambda m: m.group(1) + "%s *.%s;" % (domain, domain), conf, count=1)
                if n and new_conf != conf:
                    with open(nginx_conf, "w", encoding="utf-8") as f:
                        f.write(new_conf)
                    t = xray_core._run(["nginx", "-t"], timeout=15)
                    if t.returncode == 0:
                        xray_core._run("systemctl reload nginx 2>/dev/null || systemctl start nginx 2>/dev/null")
                        audit(actor["username"], actor["role"], "domain_nginx", domain, "ok")
                    else:
                        audit(actor["username"], actor["role"], "domain_nginx", domain, "echec",
                              (t.stderr or "")[:200])
                        return False, ("Domaine enregistre mais nginx -t refuse la configuration: %s"
                                       % (t.stderr or t.stdout or "").strip()[:200])
            except Exception as exc:
                return False, "Domaine enregistre mais mise a jour nginx echouee: %s" % exc
    audit(actor["username"], actor["role"], "domain_set", domain, "ok")
    return True, "Domaine enregistre: %s" % domain


def cert_status(actor):
    _require(actor, "*")
    import cert_core
    return True, cert_core.cert_info()


def cert_ensure(actor, domain=None):
    _require(actor, "*")
    import cert_core
    dom = domain or sync_domain_setting()
    if not dom:
        return False, "Configurez d'abord le domaine."
    ok, msg = cert_core.issue_cert(dom, server_host=_server_host())
    audit(actor["username"], actor["role"], "cert_issue", dom, "ok" if ok else "echec", str(msg)[:200])
    return ok, msg


def cert_renew(actor):
    _require(actor, "*")
    import cert_core
    dom = sync_domain_setting()
    if not dom:
        return False, "Configurez d'abord le domaine."
    ok, msg = cert_core.renew_cert(dom)
    audit(actor["username"], actor["role"], "cert_renew", dom, "ok" if ok else "echec", str(msg)[:200])
    return ok, msg


def _server_host():
    try:
        with open("/etc/continent/repo.conf", "r", encoding="utf-8") as f:
            for line in f:
                if line.strip().startswith("SERVER_HOST="):
                    return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return "https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main"


def re_domain(domain):
    import re
    return bool(re.match(r"^(?=.{3,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,}$", domain))


def read_logs(actor, kind="xray", lines=60):
    _require(actor, "audit.view")
    if store.NO_RESTART or os.name == "nt":
        return True, "Journaux indisponibles dans cet environnement."
    import subprocess
    lines = max(5, min(int(lines or 60), 500))
    if kind == "audit":
        rows = store.query("SELECT ts, actor, action, target, result FROM audit_log ORDER BY id DESC LIMIT ?",
                           (lines,))
        return True, "\n".join("%s %s %s %s %s" % (r["ts"], r["actor"], r["action"],
                                                     r["target"], r["result"]) for r in rows)
    files = {
        "xray": "/var/log/xray/error.log", "access": "/var/log/xray/access.log",
        "nginx": "/var/log/nginx/error.log", "panel": "journal:continentpanel",
        "bot": "journal:continentbot", "system": "journal:system",
    }
    src = files.get(kind, files["xray"])
    if src.startswith("journal:"):
        res = subprocess.run(["journalctl", "-u", src.split(":", 1)[1], "-n", str(lines),
                              "--no-pager"], capture_output=True, text=True)
        return True, (res.stdout or res.stderr or "").strip()
    if not os.path.exists(src):
        return True, "Fichier de journal introuvable: %s" % src
    try:
        with open(src, "r", errors="replace") as f:
            return True, "".join(f.readlines()[-lines:]).strip()
    except OSError as exc:
        return False, str(exc)


def check_port(actor, port, proto, listen="0.0.0.0"):
    _require(actor, "ports.view")
    try:
        port = int(port)
    except Exception:
        return False, "Port invalide."
    if port < 1 or port > 65535:
        return False, "Port invalide."
    if proto not in ("tcp", "udp"):
        return False, "Protocole reseau invalide."
    conflicts = ports_core.find_conflicts(port, proto, listen)
    if conflicts:
        return True, {"free": False, "conflicts": conflicts}
    return True, {"free": True, "conflicts": []}


def service_action(actor, service, action):
    _require(actor, "*")
    if service not in SRV_KEYS:
        return False, "Service inconnu."
    if action not in ("start", "stop", "restart", "status"):
        return False, "Action inconnue."
    unit = SRV_KEYS[service]
    if store.NO_RESTART:
        return True, "Action %s sur %s simulee (mode test)." % (action, unit)
    import subprocess
    if action == "status":
        res = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
        return True, res.stdout.strip() or "unknown"
    res = subprocess.run(["systemctl", action, unit], capture_output=True, text=True)
    if res.returncode != 0:
        return False, "Echec %s %s: %s" % (action, unit, (res.stderr or "").strip()[:200])
    audit(actor["username"], actor["role"], "service_%s" % action, unit, "ok")
    return True, "Service %s: %s." % (unit, action)


def system_status(actor):
    _require(actor, "*")
    info = {"domain": store.get_setting("domain", ""), "services": {}}
    for key, unit in SRV_KEYS.items():
        if store.NO_RESTART:
            info["services"][key] = "unknown"
            continue
        import subprocess
        res = subprocess.run(["systemctl", "is-active", unit], capture_output=True, text=True)
        info["services"][key] = res.stdout.strip() or "unknown"
    info["load"] = os.getloadavg() if hasattr(os, "getloadavg") else None
    try:
        st = os.statvfs("/")
        info["disk_total"] = st.f_blocks * st.f_frsize
        info["disk_free"] = st.f_bavail * st.f_frsize
    except Exception:
        pass
    if os.path.exists("/proc/meminfo"):
        try:
            mem = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    k, v = line.split(":", 1)
                    mem[k] = int(v.strip().split()[0]) * 1024
            info["mem_total"] = mem.get("MemTotal")
            info["mem_available"] = mem.get("MemAvailable")
        except Exception:
            pass
    info["uptime"] = _read_uptime()
    return True, info


def _read_uptime():
    try:
        with open("/proc/uptime") as f:
            return int(float(f.read().split()[0]))
    except Exception:
        return None


def dashboard(actor):
    """Statistiques filtrees selon le perimetre de l'acteur."""
    rows = store.list_clients(owner=_scope_owner(actor))
    by_proto = {}
    statuses = {"active": 0, "suspended": 0, "expired": 0}
    for r in rows:
        eff = _effective_status(r)
        statuses[eff] = statuses.get(eff, 0) + 1
        d = by_proto.setdefault(r["proto"], {"total": 0, "active": 0, "suspended": 0, "expired": 0})
        d["total"] += 1
        d[eff] = d.get(eff, 0) + 1
    out = {
        "accounts": {"total": len(rows), "by_status": statuses, "by_proto": by_proto},
        "configs": store.query_one("SELECT COUNT(*) AS n FROM configs")["n"],
    }
    if actor["role"] in ("owner", "admin"):
        out["users"] = store.query_one("SELECT COUNT(*) AS n FROM users")["n"]
        out["tg_users"] = store.query_one("SELECT COUNT(*) AS n FROM tg_users")["n"]
        out["pending_requests"] = store.query_one(
            "SELECT COUNT(*) AS n FROM access_requests WHERE status='pending'")["n"]
    else:
        out["quota"] = store.quota_summary(actor["username"])
    return True, out


def panel_info(actor):
    _require(actor, "*")
    domain = sync_domain_setting()
    creds = None
    path = os.path.join(store.PANEL_DATA_DIR, "credentials.txt")
    if os.path.exists(path):
        creds = path
    try:
        import cert_core
        cinfo = cert_core.cert_info()
    except Exception:
        cinfo = {}
    state = "inconnu"
    if not store.NO_RESTART and os.name != "nt":
        r = xray_core._run(["systemctl", "is-active", "continentpanel"], timeout=8)
        state = (r.stdout or "").strip() or "inconnu"
    return True, {"url": "https://%s/panel/" % domain if domain else "https://<domaine>/panel/",
                  "credentials_file": creds, "listen": "127.0.0.1:8787",
                  "domain": domain, "service": state,
                  "https_valid": bool(cinfo.get("valid")) if cinfo else None,
                  "cert_expires": cinfo.get("not_after") if cinfo else None}


def panel_reset_password(actor, new_password=None, target=None):
    """Reinitialise le mot de passe d'un proprietaire et met a jour credentials.txt (600)."""
    _require(actor, "*")
    username = target or actor["username"]
    target_row = store.get_user(username)
    if not target_row:
        return False, "Utilisateur introuvable."
    if target_row["role"] != "owner":
        return False, "Seul un compte proprietaire peut etre reinitialise ici."
    pw = new_password or secrets.token_urlsafe(12)
    if not store.PW_RE.match(pw):
        return False, "Mot de passe invalide (4-64 caracteres ASCII sans espace)."
    with store.transaction() as con:
        con.execute("UPDATE users SET pw=? WHERE username=?", (store.hash_password(pw), username))
    domain = sync_domain_setting()
    path = os.path.join(store.PANEL_DATA_DIR, "credentials.txt")
    try:
        os.makedirs(store.PANEL_DATA_DIR, exist_ok=True)
        try:
            os.chmod(store.PANEL_DATA_DIR, 0o700)
        except OSError:
            pass
        with open(path, "w", encoding="utf-8") as f:
            f.write("Panel CONTINENT TUNNEL\n")
            if domain:
                f.write("URL: https://%s/panel/\n" % domain)
            f.write("Utilisateur: %s\nMot de passe: %s\n" % (username, pw))
        os.chmod(path, 0o600)
    except OSError as exc:
        return False, "Mot de passe modifie mais fichier credentials.txt non ecrit: %s" % exc
    audit(actor["username"], actor["role"], "panel_password_reset", username, "ok")
    return True, {"username": username, "password": pw, "credentials_file": path,
                  "message": "Mot de passe du panel reinitialise pour %s." % username}


def domain_status(actor):
    _require(actor, "*")
    import socket
    import cert_core
    dom = sync_domain_setting()
    info = {"domain": dom, "cert": cert_core.cert_info(), "dns_ips": [], "public_ip": "",
            "dns_ok": False, "nginx_ok": None, "nginx_error": "", "server_name": "",
            "panel_url": "https://%s/panel/" % dom if dom else ""}
    if dom:
        try:
            info["dns_ips"] = sorted({r[4][0] for r in socket.getaddrinfo(dom, None, socket.AF_INET)})
        except Exception:
            info["dns_ips"] = []
    try:
        import license_core
        info["public_ip"] = license_core.get_public_ip()
    except Exception:
        info["public_ip"] = ""
    info["dns_ok"] = bool(info["public_ip"] and info["public_ip"] in info["dns_ips"])
    conf = "/etc/nginx/nginx.conf"
    if os.path.exists(conf):
        try:
            import re as _re
            with open(conf, "r", encoding="utf-8") as f:
                txt = f.read()
            m = _re.search(r"(?m)^\s*server_name\s+([^;]+);", txt)
            info["server_name"] = (m.group(1).strip() if m else "")
        except OSError:
            pass
    if not store.NO_RESTART and os.name != "nt":
        r = xray_core._run(["nginx", "-t"], timeout=15)
        info["nginx_ok"] = r.returncode == 0
        if r.returncode != 0:
            info["nginx_error"] = (r.stderr or r.stdout or "").strip()[:300]
    return True, info


def nodes_info(actor):
    """Noeuds de connexion publics derives des configurations actives."""
    _require(actor, "configs.view")
    dom = sync_domain_setting()
    try:
        import license_core
        public_ip = license_core.get_public_ip()
    except Exception:
        public_ip = ""
    listening = ports_core.listening_ports()
    nodes = []
    for c in store.query("SELECT * FROM configs ORDER BY protocol, id"):
        if c["protocol"] in store.XRAY_CONFIG_ONLY:
            continue
        host = c["domain"] or c["host"] or c["sni"] or dom or public_ip or "<domaine>"
        pub = int(c["public_port"] or 0) if c["expose"] == "nginx" else int(c["port"])
        scheme = "https" if pub == 443 else ("http" if pub == 80 else c["protocol"])
        if c["expose"] == "nginx":
            endpoint = "%s://%s%s%s" % (scheme, host, "" if pub in (80, 443) else ":%d" % pub,
                                         c["path"] if c["path"] and c["path"] != "/" else "/")
        else:
            endpoint = "%s:%d" % (host, pub)
        net = "udp" if c["protocol"] in ("hysteria", "masque", "wireguard") or \
            c["transport"] in ("hysteria", "masque", "mkcp") else "tcp"
        is_up = any(s["port"] == (pub if c["expose"] == "nginx" else int(c["port"]))
                    and s["proto"] == ("tcp" if c["expose"] == "nginx" else net)
                    for s in listening)
        nodes.append({"name": c["name"], "protocol": c["protocol"], "transport": c["transport"],
                      "security": c["security"], "host": host, "port": pub, "path": c["path"],
                      "endpoint": endpoint, "network": net, "enabled": bool(c["enabled"]),
                      "listening": is_up, "clients": store.query_one(
                          "SELECT COUNT(*) AS n FROM clients WHERE config_id=?", (c["id"],))["n"]})
    return True, {"domain": dom, "public_ip": public_ip, "nodes": nodes,
                  "listening_check": os.name != "nt" and bool(listening)}


def firewall_apply(actor):
    """Applique les regles de pare-feu calculees (idempotent, sans changer la politique)."""
    _require(actor, "*")
    rules = ports_core.firewall_rules()
    if store.NO_RESTART or os.name == "nt":
        return True, "%d regle(s) de pare-feu simulee(s) (mode test)." % len(rules)
    applied = 0
    failed = []
    for r in rules:
        proto = "udp" if r["proto"] == "udp" else "tcp"
        chk = xray_core._run(["iptables", "-C", "INPUT", "-p", proto, "--dport", str(r["port"]),
                              "-j", "ACCEPT"], timeout=10)
        if chk.returncode != 0:
            ins = xray_core._run(["iptables", "-I", "INPUT", "-p", proto, "--dport",
                                  str(r["port"]), "-j", "ACCEPT"], timeout=10)
            if ins.returncode != 0:
                failed.append("%d/%s" % (r["port"], proto))
                continue
        applied += 1
    if applied and os.path.exists("/usr/sbin/netfilter-persistent"):
        xray_core._run(["netfilter-persistent", "save"], timeout=20)
    audit(actor["username"], actor["role"], "firewall_apply", "%d regles" % applied, "ok",
          "echecs=%s" % (",".join(failed) or "aucun"))
    if failed:
        return False, ("%d regle(s) appliquee(s), echec pour: %s" % (applied, ", ".join(failed)))
    return True, "%d regle(s) de pare-feu appliquee(s) et sauvegardee(s)." % applied


def statistics(actor):
    _require(actor, "*")
    rows = store.query("SELECT * FROM clients")
    by_proto = {}
    statuses = {}
    traffic = 0
    used_traffic = 0
    for r in rows:
        eff = _effective_status(r)
        statuses[eff] = statuses.get(eff, 0) + 1
        p = by_proto.setdefault(r["proto"], {"total": 0, "active": 0, "expired": 0,
                                               "suspended": 0, "traffic": 0})
        p["total"] += 1
        p[eff] = p.get(eff, 0) + 1
        p["traffic"] += int(r.get("used_bytes") or 0)
        used_traffic += int(r.get("used_bytes") or 0)
        traffic += int(r.get("quota_bytes") or 0)
    by_creator = {}
    for r in rows:
        c = r.get("created_by") or "-"
        by_creator[c] = by_creator.get(c, 0) + 1
    users = store.query("SELECT role, COUNT(*) AS n FROM users GROUP BY role")
    return True, {"accounts_total": len(rows), "statuses": statuses, "by_proto": by_proto,
                  "traffic_used": used_traffic, "traffic_quota": traffic,
                  "by_creator": by_creator, "users_by_role": {u["role"]: u["n"] for u in users},
                  "configs": store.query_one("SELECT COUNT(*) AS n FROM configs")["n"],
                  "configs_enabled": store.query_one(
                      "SELECT COUNT(*) AS n FROM configs WHERE enabled=1")["n"],
                  "tg_users": store.query_one("SELECT COUNT(*) AS n FROM tg_users")["n"],
                  "audit_events": store.query_one("SELECT COUNT(*) AS n FROM audit_log")["n"]}


def system_info(actor):
    _require(actor, "*")
    import platform
    import shutil as _shutil
    info = {"hostname": platform.node(), "os": platform.platform(), "kernel": platform.release(),
            "arch": platform.machine(), "python": platform.python_version(),
            "cpu": os.cpu_count() or 0, "uptime": _read_uptime(), "load": None,
            "mem_total": None, "mem_available": None, "disk_total": None, "disk_free": None,
            "domain": sync_domain_setting(), "public_ip": "", "version": ""}
    try:
        info["load"] = os.getloadavg()
    except Exception:
        pass
    try:
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            mem = {}
            for line in f:
                k, v = line.split(":", 1)
                mem[k] = int(v.strip().split()[0]) * 1024
            info["mem_total"] = mem.get("MemTotal")
            info["mem_available"] = mem.get("MemAvailable")
    except Exception:
        pass
    try:
        st = os.statvfs("/")
        info["disk_total"] = st.f_blocks * st.f_frsize
        info["disk_free"] = st.f_bavail * st.f_frsize
    except Exception:
        pass
    try:
        import license_core
        info["public_ip"] = license_core.get_public_ip()
    except Exception:
        pass
    try:
        import update_core
        info["version"] = update_core.installed_version()
    except Exception:
        pass
    info["xray_bin"] = os.path.exists("/usr/local/bin/xray")
    info["nginx_bin"] = bool(_shutil.which("nginx"))
    info["openssl_bin"] = bool(_shutil.which("openssl"))
    return True, info


def security_status(actor):
    _require(actor, "*")
    import cert_core
    checks = []

    def add(name, ok, detail):
        checks.append({"name": name, "status": "ok" if ok else "warn", "detail": detail})

    add("Base protegee", os.path.exists(store.DB_PATH),
        "%s (permissions %s)" % (store.DB_PATH, oct(os.stat(store.DB_PATH).st_mode & 0o777)
                                 if os.path.exists(store.DB_PATH) else "absente"))
    creds = os.path.join(store.PANEL_DATA_DIR, "credentials.txt")
    if os.path.exists(creds):
        mode = os.stat(creds).st_mode & 0o777
        add("Identifiants panel", mode == 0o600, "%s (permissions %o)" % (creds, mode))
    try:
        import license_core
        lic = license_core.cached_status()
        add("Licence", bool(lic.get("valid")), "%s - %s" % (lic.get("status"), lic.get("message")))
    except Exception as exc:
        add("Licence", False, str(exc))
    cinfo = cert_core.cert_info()
    add("Certificat TLS", bool(cinfo.get("valid")), "%s (%s jours)" %
        (cinfo.get("not_after") or "absent", cinfo.get("days_left")))
    sshd = "/etc/ssh/sshd_config"
    if os.path.exists(sshd):
        try:
            with open(sshd, "r", encoding="utf-8", errors="replace") as f:
                cfg = f.read()
            import re as _re
            ports = _re.findall(r"(?m)^\s*Port\s+(\d+)", cfg) or ["22"]
            add("OpenSSH port 22", "22" in ports, "Port(s): %s" % ",".join(ports))
            pw = _re.search(r"(?m)^\s*PasswordAuthentication\s+(\w+)", cfg)
            root = _re.search(r"(?m)^\s*PermitRootLogin\s+(\w+)", cfg)
            add("Auth mot de passe SSH", bool(pw and pw.group(1).lower() == "yes"),
                "PasswordAuthentication %s" % (pw.group(1) if pw else "defaut"))
            add("Connexion root SSH", True, "PermitRootLogin %s" % (root.group(1) if root else "defaut"))
        except OSError as exc:
            add("Configuration SSH", False, str(exc))
    if not store.NO_RESTART and os.name != "nt":
        for svc, label in (("fail2ban", "Fail2ban"), ("ufw", "UFW")):
            r = xray_core._run(["systemctl", "is-active", svc], timeout=8)
            st = (r.stdout or "").strip()
            add(label, st == "active", "%s: %s" % (svc, st or "absent"))
        r = xray_core._run(["ss", "-lnt"], timeout=8)
        lines = (r.stdout or "").splitlines()
        panel_ok = any("127.0.0.1:8787" in l for l in lines)
        add("Panel sur 127.0.0.1 uniquement", panel_ok, "Ecoute locale 127.0.0.1:8787")
        public_http = any((":80 " in l or ":443 " in l) and "0.0.0.0" in l for l in lines)
        add("Nginx public 80/443", public_http, "Reverse proxy HTTPS actif" if public_http else "non detecte")
    return True, {"checks": checks}


def installation_info(actor):
    _require(actor, "*")
    import update_core
    paths = {"/opt/continent/console.py": os.path.exists("/opt/continent/console.py"),
             "/opt/continent/lib/continent_core.py": os.path.exists("/opt/continent/lib/continent_core.py"),
             "/opt/continent_panel/continentpanel.py": os.path.exists("/opt/continent_panel/continentpanel.py"),
             "/etc/continent_bot/continentbot.py": os.path.exists("/etc/continent_bot/continentbot.py"),
             "/etc/continent/continent.db": os.path.exists(store.DB_PATH),
             "/etc/xray/config.json": os.path.exists(store.XRAY_CONFIG),
             "/etc/nginx/nginx.conf": os.path.exists(store.NGINX_CONF)}
    try:
        import xray_core as _xr
        rr = _xr._run(["/usr/local/bin/xray", "version"], timeout=8)
        xray_version = (rr.stdout or rr.stderr or "").splitlines()[0] if (rr.stdout or rr.stderr) else "absent"
    except Exception:
        xray_version = "absent"
    return True, {"installed_version": update_core.installed_version(),
                  "xray_version": xray_version, "python": __import__("sys").version.split()[0],
                  "domain": sync_domain_setting(), "paths": paths,
                  "console": "/opt/continent/console.py", "panel": "/opt/continent_panel/continentpanel.py",
                  "bot": "/etc/continent_bot/continentbot.py", "data_dir": store.DATA_DIR,
                  "repo": update_core.server_host()}


def update_status(actor, fetch=True):
    _require(actor, "*")
    import update_core
    return True, update_core.status(fetch=fetch)


def license_status(actor, force=False, allow_remote=True):
    _require(actor, "*")
    import license_core
    if force:
        res = license_core.check(force_remote=True)
        audit(actor["username"], actor["role"], "license_check", res.get("status", ""),
              "ok" if res.get("valid") else "echec", res.get("message", "")[:200])
        return True, res
    if allow_remote:
        res = license_core.cached_status()
    else:
        res = license_core.cached_status(max_age=10 ** 9)
    return bool(res.get("valid")), res


def bot_config_status(actor):
    _require(actor, "*")
    path = os.path.join(store.BOT_DIR, "config.json")
    info = {"configured": False, "super_admin": None, "token_present": False,
            "service": "inconnu", "config_path": path}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            info["configured"] = bool(cfg.get("bot_token"))
            info["super_admin"] = cfg.get("super_admin")
            info["token_present"] = bool(cfg.get("bot_token"))
        except Exception as exc:
            info["error"] = str(exc)
    if not store.NO_RESTART and os.name != "nt":
        r = xray_core._run(["systemctl", "is-active", "continentbot"], timeout=8)
        info["service"] = (r.stdout or "").strip() or "inconnu"
    return True, info


# ---------------------------------------------------------------------------
# Bot Telegram : utilisateurs persistants, demandes d'acces, messagerie
# ---------------------------------------------------------------------------

def tg_touch(tg_user):
    """Enregistre/met a jour un utilisateur Telegram. Retourne (row, is_new)."""
    def _g(obj, key):
        if isinstance(obj, dict):
            return obj.get(key)
        return getattr(obj, key, None)
    tg_id = int(_g(tg_user, "id"))
    first = _g(tg_user, "first_name") or ""
    last = _g(tg_user, "last_name") or ""
    uname = _g(tg_user, "username") or ""
    with store.transaction() as con:
        row = con.execute("SELECT * FROM tg_users WHERE tg_id=?", (tg_id,)).fetchone()
        if row is None:
            con.execute(
                "INSERT INTO tg_users(tg_id,first_name,last_name,username,first_seen,last_seen,"
                "authorized,notified,blocked) VALUES(?,?,?,?,?,?,0,0,0)",
                (tg_id, first, last, uname, now(), now()))
            is_new = True
        else:
            con.execute("UPDATE tg_users SET first_name=?,last_name=?,username=?,last_seen=? "
                        "WHERE tg_id=?", (first, last, uname, now(), tg_id))
            is_new = False
    return store.query_one("SELECT * FROM tg_users WHERE tg_id=?", (tg_id,)), is_new


def tg_mark_notified(tg_id):
    with store.transaction() as con:
        cur = con.execute("UPDATE tg_users SET notified=1 WHERE tg_id=? AND notified=0",
                          (int(tg_id),))
        return cur.rowcount > 0


def tg_mark_blocked(tg_id, blocked=True):
    with store.transaction() as con:
        con.execute("UPDATE tg_users SET blocked=? WHERE tg_id=?",
                    (1 if blocked else 0, int(tg_id)))


def tg_role(tg_id):
    """Role effectif d'un utilisateur Telegram (owner/admin/... ou None)."""
    tg_id = int(tg_id)
    super_admin = store.get_setting("super_admin", "")
    if super_admin and str(tg_id) == str(super_admin):
        return {"username": "owner", "role": "owner", "status": "active", "tg_id": tg_id}
    row = store.query_one("SELECT * FROM tg_users WHERE tg_id=?", (tg_id,))
    if not row:
        return None
    if row.get("panel_user") and row.get("authorized"):
        u = store.get_user(row["panel_user"])
        if u and u.get("status", "active") == "active":
            if u.get("expires_at") and u["role"] not in ("owner", "admin"):
                exp = parse_day(u["expires_at"])
                if exp and exp < datetime.now().date():
                    return None
            return {"username": u["username"], "role": u["role"],
                    "status": u["status"], "tg_id": tg_id, "expires_at": u.get("expires_at"),
                    "parent": u.get("parent")}
    if row.get("authorized"):
        uname = _ensure_tg_user_row(tg_id)
        with store.transaction() as con:
            con.execute("UPDATE tg_users SET panel_user=? WHERE tg_id=?", (uname, tg_id))
        return {"username": uname, "role": "reseller", "status": "active",
                "tg_id": tg_id, "authorized": True}
    return None


def _ensure_tg_user_row(tg_id, role="reseller", max_days=30, quota_days=30, quota_accounts=5):
    """Cree la ligne utilisateur liee a un compte Telegram (mot de passe non utilisable)."""
    username = "tg%d" % int(tg_id)
    if store.get_user(username):
        return username
    with store.transaction() as con:
        con.execute(
            "INSERT OR IGNORE INTO users(username,pw,role,parent,max_days,quota_days,"
            "quota_days_used,quota_accounts,expires_at,status,created_by,created_at) "
            "VALUES(?,'!',?,NULL,?,?,0,?,NULL,'active','telegram',?)",
            (username, role, int(max_days), int(quota_days), int(quota_accounts), now()))
    return username


def set_tg_role(actor, tg_id, role, max_days=30, quota_days=30, quota_accounts=5, expires_at=None):
    """Change le role d'un utilisateur Telegram (owner uniquement)."""
    _owner(actor)
    if role not in ("admin", "reseller", "sub_reseller", "client"):
        return False, "Role invalide."
    row = store.query_one("SELECT * FROM tg_users WHERE tg_id=?", (int(tg_id),))
    if not row:
        return False, "Utilisateur Telegram introuvable."
    username = row.get("panel_user") or _ensure_tg_user_row(tg_id)
    with store.transaction() as con:
        if not con.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone():
            con.execute(
                "INSERT INTO users(username,pw,role,parent,max_days,quota_days,quota_days_used,"
                "quota_accounts,expires_at,status,created_by,created_at) "
                "VALUES(?,'!',?,NULL,?,?,0,?,?,'active','telegram',?)",
                (username, role, int(max_days or 0), int(quota_days or 0),
                 int(quota_accounts or 0), expires_at, now()))
        else:
            con.execute(
                "UPDATE users SET role=?,max_days=?,quota_days=?,quota_accounts=?,expires_at=?,status='active' "
                "WHERE username=?",
                (role, int(max_days or 0), int(quota_days or 0), int(quota_accounts or 0),
                 expires_at, username))
        con.execute("UPDATE tg_users SET authorized=1, panel_user=? WHERE tg_id=?",
                    (username, int(tg_id)))
    audit(actor["username"], actor["role"], "tg_role", str(tg_id), "ok", "role=%s" % role)
    return True, "Role de %s: %s." % (tg_id, role)


def tg_authorize(actor, tg_id, authorize=True, link_user=None):
    _require(actor, "*")
    row = store.query_one("SELECT * FROM tg_users WHERE tg_id=?", (int(tg_id),))
    if not row:
        return False, "Utilisateur Telegram introuvable."
    if link_user and not store.get_user(link_user):
        return False, "Utilisateur du panel introuvable."
    if authorize and not link_user and not row.get("panel_user"):
        link_user = _ensure_tg_user_row(int(tg_id))
    with store.transaction() as con:
        con.execute("UPDATE tg_users SET authorized=?, panel_user=COALESCE(?, panel_user) "
                    "WHERE tg_id=?", (1 if authorize else 0, link_user, int(tg_id)))
    audit(actor["username"], actor["role"], "tg_authorize", str(tg_id), "ok",
          "autorise" if authorize else "refuse")
    return True, "Acces Telegram %s." % ("autorise" if authorize else "refuse")


def tg_list(actor, search=None):
    _require(actor, "telegram.manage")
    rows = store.query("SELECT * FROM tg_users ORDER BY last_seen DESC")
    out = []
    for r in rows:
        if search:
            s = str(search).lower()
            if s not in (r["first_name"] or "").lower() and s not in (r["username"] or "").lower() \
                    and s not in str(r["tg_id"]):
                continue
        role = tg_role(r["tg_id"])
        out.append({
            "tg_id": r["tg_id"], "first_name": r["first_name"], "last_name": r["last_name"],
            "username": r["username"], "first_seen": r["first_seen"], "last_seen": r["last_seen"],
            "authorized": bool(role), "blocked": bool(r["blocked"]),
            "panel_user": r["panel_user"], "role": role["role"] if role else "non autorise",
            "pending_request": store.query_one(
                "SELECT COUNT(*) AS n FROM access_requests WHERE tg_id=? AND status='pending'",
                (r["tg_id"],))["n"] > 0,
        })
    return True, out


def tg_request_access(tg_id, message):
    """Cree une demande d'acces. Une seule demande en attente par utilisateur (anti-spam)."""
    tg_id = int(tg_id)
    msg = str(message or "").strip()[:1000]
    if not msg:
        return False, "Message vide."
    with store.transaction() as con:
        row = con.execute("SELECT 1 FROM tg_users WHERE tg_id=?", (tg_id,)).fetchone()
        if not row:
            return False, "Utilisateur inconnu."
        pend = con.execute(
            "SELECT id FROM access_requests WHERE tg_id=? AND status='pending'", (tg_id,)).fetchone()
        if pend:
            return False, "Demande deja en attente."
        cur = con.execute(
            "INSERT INTO access_requests(tg_id,message,ts,status) VALUES(?,?,?,'pending')",
            (tg_id, msg, now()))
        rid = cur.lastrowid
    return True, {"id": rid, "message": "Demande envoyee."}


def list_access_requests(actor, status="pending"):
    _require(actor, "telegram.manage")
    rows = store.query(
        "SELECT r.*, u.first_name, u.username AS tg_username FROM access_requests r "
        "LEFT JOIN tg_users u ON u.tg_id=r.tg_id WHERE r.status=? ORDER BY r.id DESC", (status,))
    return True, rows


def resolve_access_request(actor, req_id, accept, role="reseller", max_days=30):
    _require(actor, "*")
    r = store.query_one("SELECT * FROM access_requests WHERE id=?", (int(req_id),))
    if not r:
        return False, "Demande introuvable."
    if r["status"] != "pending":
        return False, "Demande déjà traitée."
    uname = None
    if accept:
        uname = _ensure_tg_user_row(r["tg_id"], role=(role if role in store.ROLES else "reseller"),
                                    max_days=max_days, quota_days=30, quota_accounts=5)
    with store.transaction() as con:
        con.execute("UPDATE access_requests SET status=? WHERE id=?",
                    ("accepted" if accept else "refused", int(req_id)))
        if accept:
            con.execute("UPDATE tg_users SET authorized=1, panel_user=? WHERE tg_id=?",
                        (uname, r["tg_id"]))
    audit(actor["username"], actor["role"], "access_request", str(r["tg_id"]), "ok",
          "accepte" if accept else "refuse")
    return True, {"tg_id": r["tg_id"], "accepted": bool(accept),
                  "message": "Demande acceptee." if accept else "Demande refusee."}


def get_tg_user(tg_id):
    return store.query_one("SELECT * FROM tg_users WHERE tg_id=?", (int(tg_id),))


# --- Conversations ---

def conv_open(actor, tg_id, reuse=True):
    """Ouvre une conversation individuelle. Ferme les anciennes ouvertes de ce destinataire."""
    _require(actor, "telegram.message" if actor["role"] in ("owner", "admin") else "telegram.use")
    tg_id = int(tg_id)
    if not store.query_one("SELECT 1 FROM tg_users WHERE tg_id=?", (tg_id,)):
        return False, "Utilisateur Telegram introuvable."
    with store.transaction() as con:
        if reuse:
            row = con.execute(
                "SELECT * FROM conversations WHERE tg_id=? AND status='open' ORDER BY id DESC LIMIT 1",
                (tg_id,)).fetchone()
            if row:
                return True, {"id": row["id"], "tg_id": tg_id, "status": "open"}
        con.execute("UPDATE conversations SET status='closed', closed_at=? WHERE tg_id=? AND status='open'",
                    (now(), tg_id))
        cur = con.execute(
            "INSERT INTO conversations(tg_id,status,opened_at,opened_by) VALUES(?,'open',?,?)",
            (tg_id, now(), actor["username"]))
        cid = cur.lastrowid
    return True, {"id": cid, "tg_id": tg_id, "status": "open"}


def conv_close(actor, conv_id):
    _require(actor, "telegram.message" if actor["role"] in ("owner", "admin") else "telegram.use")
    c = store.query_one("SELECT * FROM conversations WHERE id=?", (int(conv_id),))
    if not c:
        return False, "Conversation introuvable."
    with store.transaction() as con:
        con.execute("UPDATE conversations SET status='closed', closed_at=? WHERE id=?",
                    (now(), int(conv_id)))
    return True, "Conversation fermee."


def conv_can_send(actor, conv_id):
    """Verifie qu'une conversation est ouverte avant tout envoi administrateur."""
    _require(actor, "telegram.message")
    c = store.query_one("SELECT * FROM conversations WHERE id=?", (int(conv_id),))
    if not c:
        return False, "Conversation introuvable."
    if c["status"] != "open":
        return False, "Conversation fermee : ouvrez une nouvelle conversation."
    return True, c


def conv_record(tg_id, direction, sender, text, delivered=True, conv_id=None):
    tg_id = int(tg_id)
    with store.transaction() as con:
        if conv_id is None:
            row = con.execute(
                "SELECT * FROM conversations WHERE tg_id=? AND status='open' ORDER BY id DESC LIMIT 1",
                (tg_id,)).fetchone()
            if row is None and direction == "in":
                cur = con.execute(
                    "INSERT INTO conversations(tg_id,status,opened_at,opened_by) VALUES(?,'open',?,?)",
                    (tg_id, now(), "user"))
                conv_id = cur.lastrowid
            elif row is not None:
                conv_id = row["id"]
            else:
                cur = con.execute(
                    "INSERT INTO conversations(tg_id,status,opened_at,opened_by) VALUES(?,'closed',?,?)",
                    (tg_id, now(), "system"))
                conv_id = cur.lastrowid
        cur = con.execute(
            "INSERT INTO messages(conv_id,tg_id,direction,sender,text,ts,delivered) "
            "VALUES(?,?,?,?,?,?,?)",
            (conv_id, tg_id, direction, sender, str(text)[:4000], now(), 1 if delivered else 0))
    return cur.lastrowid


def conv_messages(actor, conv_id):
    _require(actor, "telegram.message" if actor["role"] in ("owner", "admin") else "telegram.use")
    return True, store.query("SELECT * FROM messages WHERE conv_id=? ORDER BY id", (int(conv_id),))


def conv_list(actor, search=None):
    _require(actor, "telegram.manage")
    rows = store.query(
        "SELECT c.*, u.first_name, u.username AS tg_username, u.blocked FROM conversations c "
        "LEFT JOIN tg_users u ON u.tg_id=c.tg_id ORDER BY c.id DESC")
    out = []
    for r in rows:
        if search and str(search).lower() not in (r["first_name"] or "").lower() \
                and str(search).lower() not in (r["tg_username"] or "").lower() \
                and str(search) not in str(r["tg_id"]):
            continue
        last = store.query_one(
            "SELECT text, ts, direction FROM messages WHERE conv_id=? ORDER BY id DESC LIMIT 1",
            (r["id"],))
        out.append({
            "id": r["id"], "tg_id": r["tg_id"], "status": r["status"],
            "opened_at": r["opened_at"], "closed_at": r["closed_at"],
            "first_name": r["first_name"], "tg_username": r["tg_username"],
            "blocked": bool(r["blocked"]), "last_message": last,
            "unread": store.query_one(
                "SELECT COUNT(*) AS n FROM messages WHERE conv_id=? AND direction='in' AND delivered=1",
                (r["id"],))["n"],
        })
    return True, out


def conv_get_for_user(tg_id):
    """Conversation ouverte courante d'un utilisateur Telegram (ou None)."""
    return store.query_one(
        "SELECT * FROM conversations WHERE tg_id=? AND status='open' ORDER BY id DESC LIMIT 1",
        (int(tg_id),))


def _plain(text):
    """Retire les balises HTML Telegram d'un message moteur."""
    import re
    return re.sub(r"<[^>]+>", "", str(text))


def strip_html(text):
    return _plain(text)
