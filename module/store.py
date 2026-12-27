"""CONTINENT TUNNEL - couche de stockage unifiee.

Toutes les interfaces (terminal, panel web, bot Telegram) utilisent cette
meme base SQLite. Les ecritures passent par une transaction IMMEDIATE pour
eviter les incoherences quand deux interfaces agissent en meme temps.
"""
import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta

DATA_DIR = os.environ.get("CONTINENT_DATA_DIR", "/etc/continent")
DB_PATH = os.environ.get("CONTINENT_DB", os.path.join(DATA_DIR, "continent.db"))
XRAY_CONFIG = os.environ.get("CONTINENT_XRAY_CONFIG", "/etc/xray/config.json")
XRAY_DIR = os.environ.get("CONTINENT_XRAY_DIR", os.path.dirname(XRAY_CONFIG))
NGINX_CONF = os.environ.get("CONTINENT_NGINX_CONF", "/etc/nginx/nginx.conf")
NGINX_ROUTES = os.environ.get("CONTINENT_NGINX_ROUTES", "/etc/nginx/conf.d/continent_routes.conf")
NGINX_CERT = os.environ.get("CONTINENT_NGINX_CERT", "/etc/xray/xray.crt")
NGINX_KEY = os.environ.get("CONTINENT_NGINX_KEY", "/etc/xray/xray.key")
PANEL_DATA_DIR = os.environ.get("CONTINENT_PANEL_DIR", "/opt/continent_panel")
PANEL_CONFIG = os.path.join(PANEL_DATA_DIR, "config.json")
BOT_DIR = os.environ.get("CONTINENT_BOT_DIR", "/etc/continent_bot")
BACKUP_DIR = os.environ.get("CONTINENT_BACKUP_DIR", "/var/backups/continent")
NO_RESTART = os.environ.get("CONTINENT_NO_RESTART", "0") == "1"

NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{2,32}$")
PW_RE = re.compile(r"^[\x21-\x7e]{4,64}$")

ROLES = ("owner", "admin", "reseller", "sub_reseller", "client")

PROTOCOLS = (
    "ssh", "zivpn", "udp",
    "vless", "vmess", "trojan", "shadowsocks", "socks", "http",
    "wireguard", "hysteria", "masque", "tunnel",
)
# Protocoles geres par le moteur Xray (accounts stockees dans la base).
XRAY_PROTOS = ("vless", "vmess", "trojan", "shadowsocks", "socks", "http",
               "wireguard", "hysteria", "masque")
# Protocoles Xray sans authentification par compte (configuration seulement).
XRAY_CONFIG_ONLY = ("tunnel",)
# Protocoles adosses a un compte systeme (SSH / ZIVPN).
SYS_PROTOS = ("ssh", "zivpn", "udp")
ALL_PROTOS = XRAY_PROTOS + XRAY_CONFIG_ONLY + SYS_PROTOS

# Transports et securites valides par protocole (doc officielle Xray).
# Valeur ("none", "tls", "reality") = securites autorisees.
XRAY_MATRIX = {
    "vless": {
        "raw": ("none", "tls", "reality"),
        "xhttp": ("none", "tls", "reality"),
        "xdrive": ("none", "tls"),
        "mkcp": ("none", "tls"),
        "grpc": ("none", "tls", "reality"),
        "websocket": ("none", "tls"),
        "httpupgrade": ("none", "tls"),
        "hysteria": ("tls",),
        "masque": ("tls",),
    },
    "vmess": {
        "raw": ("none", "tls", "reality"),
        "xhttp": ("none", "tls", "reality"),
        "mkcp": ("none", "tls"),
        "grpc": ("none", "tls", "reality"),
        "websocket": ("none", "tls"),
        "httpupgrade": ("none", "tls"),
        "hysteria": ("tls",),
    },
    "trojan": {
        "raw": ("none", "tls", "reality"),
        "xhttp": ("none", "tls", "reality"),
        "mkcp": ("none", "tls"),
        "grpc": ("none", "tls", "reality"),
        "websocket": ("none", "tls"),
        "httpupgrade": ("none", "tls"),
        "hysteria": ("tls",),
    },
    "shadowsocks": {
        "raw": ("none", "tls", "reality"),
        "xhttp": ("none", "tls", "reality"),
        "mkcp": ("none", "tls"),
        "grpc": ("none", "tls", "reality"),
        "websocket": ("none", "tls"),
        "httpupgrade": ("none", "tls"),
    },
    "socks": {
        "raw": ("none", "tls"),
        "websocket": ("none", "tls"),
        "grpc": ("none", "tls"),
        "httpupgrade": ("none", "tls"),
        "xhttp": ("none", "tls"),
    },
    "http": {
        "raw": ("none", "tls", "reality"),
        "xhttp": ("none", "tls", "reality"),
        "mkcp": ("none", "tls"),
        "grpc": ("none", "tls", "reality"),
        "websocket": ("none", "tls"),
        "httpupgrade": ("none", "tls"),
    },
    "wireguard": {"none": ("none",)},
    "hysteria": {"hysteria": ("tls",)},
    "masque": {"masque": ("tls",)},
    "tunnel": {"raw": ("none",), "xhttp": ("none",), "websocket": ("none",),
               "grpc": ("none",), "httpupgrade": ("none",), "mkcp": ("none",)},
}
TRANSPORT_ALIASES = {"tcp": "raw", "ws": "websocket", "splithttp": "xhttp", "kcp": "mkcp"}

BASE_PORTS = [
    {"service": "OpenSSH", "port": 22, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Dropbear", "port": 109, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Dropbear", "port": 143, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Stunnel5", "port": 447, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Stunnel5", "port": 777, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Stunnel5", "port": 442, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Nginx HTTP", "port": 80, "proto": "tcp", "listen": "0.0.0.0", "shared": True},
    {"service": "Nginx HTTPS", "port": 443, "proto": "tcp", "listen": "0.0.0.0", "shared": True},
    {"service": "OpenVPN TCP", "port": 1194, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "OpenVPN UDP", "port": 2200, "proto": "udp", "listen": "0.0.0.0", "shared": False},
    {"service": "OHP", "port": 8000, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Squid", "port": 3128, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "Squid", "port": 8080, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "SlowDNS", "port": 53, "proto": "udp", "listen": "0.0.0.0", "shared": False},
    {"service": "SlowDNS", "port": 53, "proto": "tcp", "listen": "0.0.0.0", "shared": False},
    {"service": "ZIVPN", "port": 5667, "proto": "udp", "listen": "0.0.0.0", "shared": False},
    {"service": "UDP Custom", "port": 36712, "proto": "udp", "listen": "0.0.0.0", "shared": False},
    {"service": "BadVPN", "port": 7100, "proto": "udp", "listen": "127.0.0.1", "shared": False},
    {"service": "BadVPN", "port": 7200, "proto": "udp", "listen": "127.0.0.1", "shared": False},
    {"service": "BadVPN", "port": 7300, "proto": "udp", "listen": "127.0.0.1", "shared": False},
    {"service": "Panel web", "port": 8787, "proto": "tcp", "listen": "127.0.0.1", "shared": False},
    {"service": "Xray API", "port": 10085, "proto": "tcp", "listen": "127.0.0.1", "shared": False},
    {"service": "SSH WS backend", "port": 2080, "proto": "tcp", "listen": "127.0.0.1", "shared": False},
]

_init_lock = threading.RLock()
_initialized = False


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def today():
    return datetime.now().strftime("%Y-%m-%d")


def parse_day(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _connect():
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA busy_timeout=30000")
    try:
        con.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    con.execute("PRAGMA foreign_keys=ON")
    return con


@contextmanager
def transaction():
    """Transaction serialisee (BEGIN IMMEDIATE) : pas de mise a jour perdue."""
    init_db()
    con = _connect()
    try:
        con.execute("BEGIN IMMEDIATE")
        yield con
        con.execute("COMMIT")
    except Exception:
        try:
            con.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        con.close()


def query(sql, args=()):
    init_db()
    con = _connect()
    try:
        return [dict(r) for r in con.execute(sql, args).fetchall()]
    finally:
        con.close()


def query_one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    pw TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'reseller',
    parent TEXT,
    max_days INTEGER NOT NULL DEFAULT 30,
    quota_days INTEGER NOT NULL DEFAULT 0,
    quota_days_used INTEGER NOT NULL DEFAULT 0,
    quota_accounts INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT,
    status TEXT NOT NULL DEFAULT 'active',
    created_by TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    proto TEXT NOT NULL,
    username TEXT NOT NULL,
    config_id INTEGER,
    secret TEXT,
    expiry TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    quota_bytes INTEGER NOT NULL DEFAULT 0,
    used_bytes INTEGER NOT NULL DEFAULT 0,
    granted_days INTEGER NOT NULL DEFAULT 0,
    created_by TEXT,
    created_at TEXT,
    note TEXT,
    UNIQUE(proto, username, config_id)
);
CREATE TABLE IF NOT EXISTS configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    protocol TEXT NOT NULL,
    transport TEXT NOT NULL DEFAULT 'raw',
    security TEXT NOT NULL DEFAULT 'none',
    listen TEXT NOT NULL DEFAULT '127.0.0.1',
    port INTEGER NOT NULL,
    path TEXT NOT NULL DEFAULT '',
    host TEXT NOT NULL DEFAULT '',
    sni TEXT NOT NULL DEFAULT '',
    domain TEXT NOT NULL DEFAULT '',
    cert TEXT NOT NULL DEFAULT '',
    key TEXT NOT NULL DEFAULT '',
    flow TEXT NOT NULL DEFAULT '',
    extra TEXT NOT NULL DEFAULT '{}',
    expose TEXT NOT NULL DEFAULT 'direct',
    public_port INTEGER NOT NULL DEFAULT 0,
    enabled INTEGER NOT NULL DEFAULT 1,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS tg_users (
    tg_id INTEGER PRIMARY KEY,
    first_name TEXT,
    last_name TEXT,
    username TEXT,
    first_seen TEXT,
    last_seen TEXT,
    authorized INTEGER NOT NULL DEFAULT 0,
    notified INTEGER NOT NULL DEFAULT 0,
    panel_user TEXT,
    blocked INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    opened_at TEXT,
    closed_at TEXT,
    opened_by TEXT
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conv_id INTEGER NOT NULL,
    tg_id INTEGER NOT NULL,
    direction TEXT NOT NULL,
    sender TEXT,
    text TEXT NOT NULL,
    ts TEXT NOT NULL,
    delivered INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS access_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER NOT NULL,
    message TEXT,
    ts TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    actor TEXT,
    role TEXT,
    action TEXT NOT NULL,
    target TEXT,
    result TEXT,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS idx_clients_proto ON clients(proto);
CREATE INDEX IF NOT EXISTS idx_clients_creator ON clients(created_by);
CREATE INDEX IF NOT EXISTS idx_messages_conv ON messages(conv_id);
CREATE INDEX IF NOT EXISTS idx_audit_ts ON audit_log(ts);
"""

SCHEMA_VERSION = 2


def init_db():
    global _initialized
    if _initialized and os.path.exists(DB_PATH):
        return
    with _init_lock:
        if _initialized and os.path.exists(DB_PATH):
            return
        os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
        con = _connect()
        try:
            con.executescript(SCHEMA)
            row = con.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            if not row:
                con.execute("INSERT OR REPLACE INTO meta(key,value) VALUES('schema_version',?)",
                            (str(SCHEMA_VERSION),))
        finally:
            con.close()
        _initialized = True


def get_setting(key, default=None):
    row = query_one("SELECT value FROM settings WHERE key=?", (key,))
    return row["value"] if row else default


def set_setting(key, value):
    with transaction() as con:
        con.execute("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (key, str(value)))


def audit(actor, role, action, target="", result="ok", detail=""):
    try:
        with transaction() as con:
            con.execute(
                "INSERT INTO audit_log(ts,actor,role,action,target,result,detail) VALUES(?,?,?,?,?,?,?)",
                (now(), str(actor or ""), str(role or ""), action, str(target or ""),
                 str(result or ""), str(detail or "")[:500]),
            )
    except Exception:
        pass


def list_audit(limit=200):
    return query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (int(limit),))


def hash_password(pw, salt=None, iters=200000):
    import hashlib
    salt = salt or os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), int(iters))
    return "pbkdf2$%d$%s$%s" % (int(iters), salt, dk.hex())


def verify_password(pw, stored):
    import hashlib
    import hmac
    try:
        kind, iters, salt, digest = str(stored).split("$")
        if kind != "pbkdf2":
            return False
        cand = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), int(iters)).hex()
        return hmac.compare_digest(cand, digest)
    except Exception:
        return False


def make_token():
    return uuid.uuid4().hex


# ---------------------------------------------------------------------------
# Utilisateurs / roles / quotas
# ---------------------------------------------------------------------------

def get_user(username):
    return query_one("SELECT * FROM users WHERE username=?", (username,))


def list_users():
    return query("SELECT * FROM users ORDER BY role, username")


def quota_summary(username):
    u = get_user(username)
    if not u:
        return None
    active = query_one(
        "SELECT COUNT(*) AS n FROM clients WHERE created_by=? AND status='active'", (username,)
    )["n"]
    distributed = query_one(
        "SELECT COUNT(*) AS n FROM clients WHERE created_by=?", (username,)
    )["n"]
    unlimited = u["role"] in ("owner", "admin")
    qd = int(u["quota_days"] or 0)
    used = int(u["quota_days_used"] or 0)
    qa = int(u["quota_accounts"] or 0)
    return {
        "username": username,
        "role": u["role"],
        "unlimited": unlimited,
        "received_days": None if unlimited else qd,
        "allocated_days": used,
        "consumed_days": used,
        "remaining_days": None if unlimited else max(0, qd - used),
        "accounts_limit": None if unlimited else qa,
        "accounts_distributed": distributed,
        "accounts_active": active,
        "accounts_remaining": None if unlimited else max(0, qa - active) if qa else 0,
        "max_days": int(u["max_days"] or 0),
        "expires_at": u["expires_at"],
    }


def find_account(nick, proto=None, config_id=None):
    if config_id is not None:
        return query_one(
            "SELECT * FROM clients WHERE proto=? AND username=? AND config_id=?",
            (proto, nick, config_id),
        )
    return query_one("SELECT * FROM clients WHERE proto=? AND username=?", (proto, nick))


def find_account_any(nick, proto=None):
    if proto:
        return query("SELECT * FROM clients WHERE proto=? AND username=?", (proto, nick))
    return query("SELECT * FROM clients WHERE username=?", (nick,))


def list_clients(proto=None, status=None, owner=None, search=None):
    sql = "SELECT * FROM clients WHERE 1=1"
    args = []
    if proto:
        sql += " AND proto=?"
        args.append(proto)
    if status:
        sql += " AND status=?"
        args.append(status)
    if owner:
        sql += " AND created_by=?"
        args.append(owner)
    if search:
        sql += " AND username LIKE ?"
        args.append("%" + search + "%")
    sql += " ORDER BY proto, username, config_id"
    return query(sql, args)


def is_admin(role):
    return role in ("owner", "admin")


def can_manage_accounts(role):
    return role in ("owner", "admin", "reseller", "sub_reseller")
