"""CONTINENT TUNNEL - moteur Xray (configuration JSON + comptes).

Le fichier /etc/xray/config.json est entierement genere depuis la base et
reste un JSON valide. Aucun marqueur commentaire n'est necessaire.
"""
import json
import os
import stat
import subprocess
import sys
import uuid
from datetime import datetime, timedelta

import store
import xray_conf
from store import now, today, parse_day


def _run(cmd, timeout=20):
    try:
        return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True,
                              text=True, timeout=timeout)
    except Exception as exc:
        return subprocess.CompletedProcess(cmd, 1, "", str(exc))


def _configs(include_disabled=False):
    sql = "SELECT * FROM configs"
    if not include_disabled:
        sql += " WHERE enabled=1"
    sql += " ORDER BY id"
    return store.query(sql)


def _clients_map():
    rows = store.query("SELECT * FROM clients WHERE id IS NOT NULL ORDER BY id")
    out = {}
    for r in rows:
        out.setdefault(r["config_id"], []).append(r)
    return out


def read_existing_base():
    """Recupere dns/outbounds/routing d'un config existant valide (sans commentaires)."""
    try:
        with open(store.XRAY_CONFIG, "r", encoding="utf-8") as f:
            raw = "\n".join(l for l in f.read().splitlines() if not l.lstrip().startswith("#"))
        doc = json.loads(raw)
        return {k: doc[k] for k in ("dns", "outbounds", "routing", "log") if k in doc}
    except Exception:
        return {}


def render_nginx_routes(configs):
    lines = ["# Genere par CONTINENT TUNNEL - ne pas modifier a la main"]
    seen = set()
    for c in configs:
        if not int(c.get("enabled", 1)) or c.get("expose") != "nginx":
            continue
        path = c.get("path") or ""
        if not path or path == "/":
            continue
        if not path.startswith("/"):
            path = "/" + path
        key = (int(c.get("public_port") or 443), path)
        if key in seen:
            continue
        seen.add(key)
        target = "http://127.0.0.1:%d" % int(c["port"])
        if c["transport"] == "grpc":
            lines.append("location ^~ %s {" % path)
            lines += [
                '    if ($content_type !~ "^application/grpc") { return 404; }',
                "    client_max_body_size 0;",
                "    grpc_set_header X-Real-IP $remote_addr;",
                "    grpc_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
                "    grpc_set_header Host $host;",
                "    grpc_pass grpc://127.0.0.1:%d;" % int(c["port"]),
                "}",
            ]
        else:
            lines.append("location = %s {" % path)
            lines += [
                "    proxy_pass %s;" % target,
                "    proxy_http_version 1.1;",
                "    proxy_set_header Upgrade $http_upgrade;",
                "    proxy_set_header Connection $connection_upgrade;",
                "    proxy_set_header Host $host;",
                "    proxy_set_header X-Real-IP $remote_addr;",
                "    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
                "    proxy_read_timeout 3600s;",
                "    proxy_send_timeout 3600s;",
                "    proxy_buffering off;",
                "}",
            ]
    return "\n".join(lines) + "\n"


def apply(check=True):
    """Ecrit la config Xray + les routes nginx depuis la base.

    Retourne (ok, message). En cas d'echec de validation, l'ancienne
    configuration reste intacte.
    """
    configs = _configs(include_disabled=True)
    clients = _clients_map()
    doc = xray_conf.render_xray_config(configs, clients, read_existing_base())
    errs = xray_conf.validate_xray_doc(doc)
    if errs:
        return False, "Configuration Xray invalide: " + "; ".join(errs)
    # Routes nginx des configurations partageant 80/443 (ecrites avant le test
    # Xray pour que nginx/panel restent disponibles meme si Xray echoue).
    try:
        routes = render_nginx_routes(configs)
        os.makedirs(os.path.dirname(store.NGINX_ROUTES) or ".", exist_ok=True)
        routes_tmp = store.NGINX_ROUTES + ".new"
        with open(routes_tmp, "w", encoding="utf-8") as f:
            f.write(routes)
        os.replace(routes_tmp, store.NGINX_ROUTES)
    except Exception:
        pass
    # Xray 26+ detecte le format par l'extension : le fichier de test doit finir par .json.
    tmp = store.XRAY_CONFIG + ".new.json"
    os.makedirs(os.path.dirname(store.XRAY_CONFIG) or ".", exist_ok=True)
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)
    os.chmod(tmp, 0o644)
    if check and os.path.exists("/usr/local/bin/xray") and not store.NO_RESTART:
        res = _run(["/usr/local/bin/xray", "run", "-test", "-config", tmp])
        if res.returncode != 0:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            return False, "Test Xray refuse: " + (res.stderr or res.stdout).strip()[:300]
    os.replace(tmp, store.XRAY_CONFIG)
    if not store.NO_RESTART:
        # reset-failed evite le blocage "start-limit-hit" apres des redemarrages rapides.
        _run("systemctl reset-failed xray 2>/dev/null; systemctl restart xray 2>/dev/null")
        if os.path.exists("/etc/nginx/nginx.conf"):
            nres = _run("nginx -t 2>/dev/null")
            if nres.returncode == 0:
                act = _run("systemctl is-active nginx 2>/dev/null")
                if act.returncode == 0:
                    _run("systemctl reload nginx 2>/dev/null")
                else:
                    _run("systemctl start nginx 2>/dev/null")
    return True, "Configuration Xray appliquee."


def ensure_defaults():
    """Initialise les configurations par defaut et importe un ancien config.json."""
    if store.query_one("SELECT COUNT(*) AS n FROM configs")["n"]:
        return
    legacy = []
    _legacy_marks = {}
    try:
        with open(store.XRAY_CONFIG, "r", encoding="utf-8") as f:
            raw = f.read()
        # Marqueurs de l'ancien format: "#& user expiry uuid", "#@ user expiry uuid", "### user expiry uuid"
        marks = {}
        for line in raw.splitlines():
            s = line.strip()
            for prefix in ("#&", "#@", "###"):
                if s.startswith(prefix + " "):
                    parts = s.split()
                    if len(parts) >= 4:
                        marks[parts[3]] = (parts[1], parts[2])
        clean = "\n".join(l for l in raw.splitlines() if not l.lstrip().startswith("#"))
        legacy = json.loads(clean).get("inbounds", [])
        _legacy_marks = marks
    except Exception:
        legacy = []
        _legacy_marks = {}

    with store.transaction() as con:
        if con.execute("SELECT COUNT(*) AS n FROM configs").fetchone()[0]:
            return
        defaults = xray_conf.default_configs()
        if legacy:
            # Reconstruit les configurations a partir des inbounds existants.
            by_key = {}
            for ib in legacy:
                proto = ib.get("protocol")
                if proto in ("dokodemo-door", "tunnel") or proto not in store.XRAY_MATRIX:
                    continue
                ss = ib.get("streamSettings") or {}
                transport = xray_conf.normalize_transport(ss.get("network") or ss.get("method") or "raw")
                if proto == "wireguard":
                    transport = "none"
                path = ""
                if transport == "websocket":
                    path = (ss.get("wsSettings") or {}).get("path", "/")
                elif transport == "grpc":
                    path = (ss.get("grpcSettings") or {}).get("serviceName", "")
                elif transport == "httpupgrade":
                    path = (ss.get("httpupgradeSettings") or {}).get("path", "/")
                elif transport == "xhttp":
                    path = (ss.get("xhttpSettings") or {}).get("path", "/")
                security = ss.get("security", "none")
                port = int(ib.get("port", 0) or 0)
                listen = ib.get("listen") or "127.0.0.1"
                # Les inbounds des anciennes configs partagent 443 via nginx.
                expose = "nginx" if transport in ("websocket", "grpc", "httpupgrade", "xhttp") \
                    and listen == "127.0.0.1" else "direct"
                suffix = {"websocket": "ws", "grpc": "grpc", "raw": "tcp", "httpupgrade": "hu",
                          "xhttp": "xhttp", "mkcp": "kcp"}.get(transport, transport)
                name = "%s-%s" % (proto, suffix)
                if name in by_key:
                    name = "%s-%d" % (name, port)
                by_key[name] = True
                extra = {}
                if proto == "wireguard":
                    extra = {"secret_key": (ib.get("settings") or {}).get("secretKey", "")}
                ex = json.dumps(extra)
                con.execute(
                    "INSERT INTO configs(name,protocol,transport,security,listen,port,path,"
                    "host,sni,domain,cert,key,flow,extra,expose,public_port,enabled,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (name, proto, transport, security, listen, port, path, "", "", "",
                     store.NGINX_CERT, store.NGINX_KEY, "", ex, expose,
                     443 if expose == "nginx" else 0, 1, now()))
                cid = con.execute("SELECT last_insert_rowid() AS id").fetchone()[0]
                clients = (ib.get("settings") or {}).get("clients") \
                    or (ib.get("settings") or {}).get("accounts") or []
                for cl in clients:
                    if proto == "shadowsocks":
                        secret = cl.get("password", "")
                        nick = cl.get("email")
                    elif proto == "vless" or proto == "vmess":
                        secret = cl.get("id", "")
                        nick = cl.get("email")
                    elif proto == "trojan":
                        secret = cl.get("password", "")
                        nick = cl.get("email")
                    else:
                        secret = cl.get("pass", "")
                        nick = cl.get("user") or cl.get("email")
                    if not nick or not secret:
                        continue
                    exp = ""
                    if secret in _legacy_marks and _legacy_marks[secret][0] == nick:
                        exp = _legacy_marks[secret][1]
                    if not exp:
                        exp = (datetime.now() + timedelta(days=30)).strftime("%Y-%m-%d")
                    try:
                        con.execute(
                            "INSERT INTO clients(proto,username,config_id,secret,expiry,status,"
                            "quota_bytes,used_bytes,granted_days,created_by,created_at) "
                            "VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                            (proto, nick, cid, secret, exp, "active", 0, 0, 30, "legacy", now()))
                    except Exception:
                        pass
        else:
            for d in defaults:
                ex = json.dumps(d.pop("extra"))
                con.execute(
                    "INSERT INTO configs(name,protocol,transport,security,listen,port,path,"
                    "host,sni,domain,cert,key,flow,extra,expose,public_port,enabled,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (d["name"], d["protocol"], d["transport"], d["security"], d["listen"],
                     d["port"], d["path"], d["host"], d["sni"], d["domain"], d["cert"],
                     d["key"], d["flow"], ex, d["expose"], d["public_port"], 1, now()))
    apply()


# ---------------------------------------------------------------------------
# Comptes Xray (la base est la source de verite ; apply() rend la config)
# ---------------------------------------------------------------------------

def generate_secret(cfg, username):
    proto = cfg["protocol"]
    extra = xray_conf.open_extra(cfg)
    if proto == "wireguard":
        priv, pub = xray_conf.wg_keypair()
        base = extra.get("address", "10.66.66.1/24")
        try:
            net = ipaddress.ip_network(base, strict=False)
            used = set()
            for c in store.query("SELECT secret FROM clients WHERE config_id=?", (cfg["id"],)):
                try:
                    used.add(json.loads(c["secret"] or "{}").get("address", ""))
                except Exception:
                    pass
            # Adresse client = premier hote libre apres le serveur.
            hosts = list(net.hosts())[1:]
            client_addr = None
            for h in hosts:
                cand = "%s/32" % h if net.version == 4 else "%s/128" % h
                if cand not in used:
                    client_addr = cand
                    break
            if not client_addr:
                client_addr = "%s/32" % hosts[-1] if hosts else "10.66.66.2/32"
        except Exception:
            client_addr = "10.66.66.2/32"
        return json.dumps({
            "private_key": priv, "public_key": pub, "address": client_addr,
            "preshared_key": "", "allowed_ips": "0.0.0.0/0, ::/0",
        })
    if proto in ("vless", "vmess"):
        return str(uuid.uuid4())
    if proto == "shadowsocks":
        return uuid.uuid4().hex[:20]
    return uuid.uuid4().hex[:16]


import ipaddress  # noqa: E402  (utilise par generate_secret)


def pick_config(proto, config_id=None):
    if config_id:
        cfg = store.query_one("SELECT * FROM configs WHERE id=? AND enabled=1", (int(config_id),))
        if not cfg:
            return None
        if cfg["protocol"] != proto:
            return None
        return cfg
    if proto in store.XRAY_CONFIG_ONLY:
        return store.query_one(
            "SELECT * FROM configs WHERE protocol=? AND enabled=1 ORDER BY id LIMIT 1", (proto,))
    return store.query_one(
        "SELECT * FROM configs WHERE protocol=? AND enabled=1 ORDER BY id LIMIT 1", (proto,))


def create_account(proto, username, days, config_id=None, created_by="system",
                   quota_bytes=0, note="", secret=None):
    cfg = pick_config(proto, config_id)
    if not cfg:
        return False, "Aucune configuration %s active. Creez une configuration d'abord." % proto
    if proto in store.XRAY_CONFIG_ONLY:
        return False, "Le protocole %s n'utilise pas de comptes (configuration seulement)." % proto
    if store.find_account(username, proto, cfg["id"]):
        return False, "Le compte %s existe deja sur cette configuration." % username
    secret = secret or generate_secret(cfg, username)
    expiry = (datetime.now() + timedelta(days=int(days))).strftime("%Y-%m-%d")
    try:
        with store.transaction() as con:
            con.execute(
                "INSERT INTO clients(proto,username,config_id,secret,expiry,status,quota_bytes,"
                "used_bytes,granted_days,created_by,created_at,note) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (proto, username, cfg["id"], secret, expiry, "active", int(quota_bytes or 0),
                 0, int(days), created_by, now(), note))
    except Exception:
        # Double clic / creation concurrente : la contrainte unique tranche.
        return False, "Le compte %s existe deja sur cette configuration." % username
    ok, msg = apply()
    if not ok:
        with store.transaction() as con:
            con.execute("DELETE FROM clients WHERE proto=? AND username=? AND config_id=?",
                        (proto, username, cfg["id"]))
        return False, msg
    return True, "Compte %s (%s) cree." % (username, proto)


def renew_account(proto, username, days, config_id=None):
    rows = _account_rows(proto, username, config_id)
    if not rows:
        return False, "Compte %s introuvable." % username
    new_expiries = []
    for r in rows:
        base = parse_day(r["expiry"]) or datetime.now().date()
        start = max(base, datetime.now().date())
        newexp = (datetime.combine(start, datetime.min.time()) + timedelta(days=int(days))).strftime("%Y-%m-%d")
        new_expiries.append((newexp, r["id"]))
    with store.transaction() as con:
        for newexp, cid in new_expiries:
            con.execute("UPDATE clients SET expiry=?, granted_days=granted_days+? WHERE id=?",
                        (newexp, int(days), cid))
    ok, msg = apply()
    return (True, "Compte %s renouvele jusqu'au %s." % (username, new_expiries[0][0])) if ok else (False, msg)


def delete_account(proto, username, config_id=None):
    rows = _account_rows(proto, username, config_id)
    if not rows:
        return False, "Compte %s introuvable." % username
    with store.transaction() as con:
        con.execute("DELETE FROM clients WHERE proto=? AND username=?", (proto, username))
    ok, msg = apply()
    if not ok:
        return False, msg
    return True, "Compte %s supprime." % username


def suspend_account(proto, username, config_id=None, reason=""):
    rows = _account_rows(proto, username, config_id)
    if not rows:
        return False, "Compte %s introuvable." % username
    with store.transaction() as con:
        con.execute("UPDATE clients SET status='suspended' WHERE proto=? AND username=?",
                    (proto, username))
    ok, msg = apply()
    if not ok:
        return False, msg
    return True, "Compte %s suspendu. %s" % (username, reason)


def resume_account(proto, username, config_id=None):
    rows = _account_rows(proto, username, config_id)
    if not rows:
        return False, "Compte %s introuvable." % username
    if (parse_day(rows[0]["expiry"]) or datetime.now().date()) < datetime.now().date():
        return False, "Compte expire : renouvelez-le avant de le reactiver."
    with store.transaction() as con:
        con.execute("UPDATE clients SET status='active' WHERE proto=? AND username=?",
                    (proto, username))
    ok, msg = apply()
    if not ok:
        return False, msg
    return True, "Compte %s reactive." % username


def _account_rows(proto, username, config_id=None):
    if config_id:
        return store.query("SELECT * FROM clients WHERE proto=? AND username=? AND config_id=?",
                           (proto, username, int(config_id)))
    return store.query("SELECT * FROM clients WHERE proto=? AND username=?", (proto, username))


def refresh_traffic():
    """Interroge l'API Xray (stats) et met a jour used_bytes. Suspend les depassements."""
    if store.NO_RESTART or not os.path.exists("/usr/local/bin/xray"):
        return []
    res = _run(["/usr/local/bin/xray", "api", "statsquery", "--server=127.0.0.1:10085",
                "-pattern", "user>>>", "-reset"], timeout=15)
    if res.returncode != 0 or not res.stdout.strip():
        return []
    try:
        data = json.loads(res.stdout)
    except Exception:
        return []
    deltas = {}
    for stat in data.get("stat", []) or []:
        name = stat.get("name", "")
        # user>>>alice@vless>>>traffic>>>uplink
        parts = name.split(">>>")
        if len(parts) < 4 or parts[0] != "user":
            continue
        email = parts[1]
        try:
            val = int(stat.get("value", 0))
        except Exception:
            continue
        deltas[email] = deltas.get(email, 0) + max(0, val)
    if not deltas:
        return []
    over = []
    for email, delta in deltas.items():
        nick, _, proto = email.partition("@")
        rows = store.query("SELECT * FROM clients WHERE proto=? AND username=?", (proto, nick))
        for r in rows:
            if r["secret"] and r["status"] == "active":
                with store.transaction() as con:
                    con.execute("UPDATE clients SET used_bytes=used_bytes+? WHERE id=?",
                                (delta, r["id"]))
                if int(r["quota_bytes"] or 0) > 0 and int(r["used_bytes"] or 0) + delta >= int(r["quota_bytes"]):
                    suspend_account(proto, nick, r["config_id"], "(quota atteint)")
                    over.append({"proto": proto, "username": nick, "config_id": r["config_id"]})
    return over


# ---------------------------------------------------------------------------
# Compatibilite avec l'ancienne API (bot / scripts)
# ---------------------------------------------------------------------------

def create_xray_account(proto, username, days, created_by_id=None):
    return create_account(proto, username, days, created_by=str(created_by_id or "system"))


def renew_xray_account(proto, username, days):
    return renew_account(proto, username, days)


def delete_xray_account(proto, username):
    return delete_account(proto, username)


def get_xray_usernames(proto):
    rows = store.query("SELECT DISTINCT username FROM clients WHERE proto=? ORDER BY username", (proto,))
    return [r["username"] for r in rows]


def get_xray_account_details(proto, username):
    rows = store.query("SELECT * FROM clients WHERE proto=? AND username=?", (proto, username))
    if not rows:
        return False, "Compte %s introuvable." % username
    r = rows[0]
    cfg = store.query_one("SELECT * FROM configs WHERE id=?", (r["config_id"],)) or {}
    links = xray_conf.build_links(cfg, r) if cfg else {}
    lines = ["Username: %s" % username, "Protocole: %s" % proto,
             "Configuration: %s" % cfg.get("name", "-"),
             "Expiration: %s" % r["expiry"], "Statut: %s" % r["status"],
             "Trafic: %d Mo" % (int(r["used_bytes"] or 0) // (1024 * 1024))]
    for k, v in links.items():
        if isinstance(v, str) and v:
            lines.append("%s: %s" % (k, v))
    return True, "\n".join(lines)
