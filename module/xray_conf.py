"""CONTINENT TUNNEL - generation de la configuration Xray et des liens clients.

Ce module ne lit ni n'ecrit de base : il transforme des configurations et des
comptes en JSON Xray valide, et construit les liens de connexion.
Les combinaisons protocole/transport/securite suivent la documentation
officielle Xray (xtls.github.io) de la version installee.
"""
import base64
import ipaddress
import json
import os
import secrets
import uuid

import store

P = 2 ** 255 - 19
A24 = 121665


def _b64u(data):
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _b64u_decode(text):
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def x25519(scalar_bytes, u_bytes):
    """RFC 7748 X25519 (implementation pure Python, verifiee par test)."""
    k = bytearray(scalar_bytes)
    k[0] &= 248
    k[31] &= 127
    k[31] |= 64
    u = int.from_bytes(u_bytes, "little") & ((1 << 255) - 1)
    x1 = u
    x2, z2 = 1, 0
    x3, z3 = u, 1
    swap = 0
    for t in range(254, -1, -1):
        kt = (k[t // 8] >> (t % 8)) & 1
        swap ^= kt
        if swap:
            x2, x3 = x3, x2
            z2, z3 = z3, z2
        swap = kt
        A = (x2 + z2) % P
        AA = (A * A) % P
        B = (x2 - z2) % P
        BB = (B * B) % P
        E = (AA - BB) % P
        C = (x3 + z3) % P
        D = (x3 - z3) % P
        DA = (D * A) % P
        CB = (C * B) % P
        x3 = ((DA + CB) ** 2) % P
        z3 = (x1 * ((DA - CB) ** 2)) % P
        x2 = (AA * BB) % P
        z2 = (E * (AA + A24 * E)) % P
    if swap:
        x2, x3 = x3, x2
        z2, z3 = z3, z2
    return ((x2 * pow(z2, P - 2, P)) % P).to_bytes(32, "little")


_BASE9 = bytes([9]) + bytes(31)


def reality_keypair():
    priv = secrets.token_bytes(32)
    pub = x25519(priv, _BASE9)
    return _b64u(priv), _b64u(pub)


def wg_keypair():
    priv = secrets.token_bytes(32)
    pub = x25519(priv, _BASE9)
    return base64.b64encode(priv).decode(), base64.b64encode(pub).decode()


def normalize_transport(t):
    t = (t or "raw").strip().lower()
    return store.TRANSPORT_ALIASES.get(t, t)


def open_extra(cfg):
    raw = cfg.get("extra")
    if isinstance(raw, dict):
        return raw
    try:
        val = json.loads(raw or "{}")
        return val if isinstance(val, dict) else {}
    except Exception:
        return {}


def _valid_path(path):
    """PATH valide : vide, '/', ou commence par '/' sans espace ni caractere de controle."""
    if path == "" or path == "/":
        return True
    if not path.startswith("/"):
        return False
    return not any(c.isspace() or ord(c) < 32 or c in "\"'\\" for c in path)


def validate_config(data, existing=None, configs=None):
    """Valide une configuration. Retourne (ok, errors, normalized)."""
    errors = []
    proto = str(data.get("protocol", "")).strip().lower()
    transport = normalize_transport(data.get("transport", "raw"))
    security = str(data.get("security", "none")).strip().lower()
    name = str(data.get("name", "")).strip()
    if not name or len(name) > 48 or not all(c.isalnum() or c in "_- ." for c in name):
        errors.append("Nom invalide (2-48 caracteres: lettres, chiffres, - _ . espace).")
    if proto not in store.XRAY_MATRIX:
        errors.append("Protocole Xray inconnu: %s" % (proto or "(vide)"))
    else:
        matrix = store.XRAY_MATRIX[proto]
        if proto == "wireguard" and transport != "none":
            errors.append("WireGuard n'utilise pas de transport (transport=none).")
        elif proto == "hysteria" and transport != "hysteria":
            errors.append("Hysteria necessite le transport hysteria et TLS.")
        elif proto == "masque" and transport != "masque":
            errors.append("MASQUE necessite le transport masque et TLS.")
        elif proto not in ("wireguard", "hysteria", "masque"):
            if transport not in matrix:
                errors.append("Transport %s non compatible avec %s." % (transport, proto))
            elif security not in matrix[transport]:
                errors.append("Securite %s non compatible avec %s + %s." % (security, proto, transport))
        if proto in ("hysteria", "masque") and security != "tls":
            errors.append("%s exige TLS." % proto)
    port = data.get("port")
    try:
        port = int(port)
    except Exception:
        port = -1
    if not (1 <= port <= 65535):
        errors.append("Port invalide (1-65535).")
    listen = str(data.get("listen") or "127.0.0.1").strip()
    try:
        ipaddress.ip_address(listen)
    except ValueError:
        errors.append("Adresse d'ecoute invalide.")
    path = str(data.get("path", "") or "").strip()
    if transport in ("websocket", "httpupgrade", "xhttp") and path in ("", None):
        path = "/"
    if transport == "grpc" and not path:
        path = name.replace(" ", "-").lower() or "grpc"
    if transport == "masque" and not path:
        path = "/masque"
    if transport in ("websocket", "httpupgrade", "xhttp"):
        if not _valid_path(path):
            errors.append("PATH invalide (doit commencer par /, sans espace).")
    if transport == "grpc" and (not path or not all(c.isalnum() or c in "-_." for c in path)):
        errors.append("serviceName gRPC invalide (lettres, chiffres, - _ .).")
    if len(path) > 128:
        errors.append("PATH trop long (128 caracteres max).")
    extra = dict(data.get("extra") or {}) if isinstance(data.get("extra"), dict) else open_extra(data)
    expose = str(data.get("expose", "direct") or "direct").strip().lower()
    public_port = data.get("public_port") or 0
    try:
        public_port = int(public_port)
    except Exception:
        public_port = 0
    if expose == "nginx":
        if public_port not in (80, 443):
            errors.append("Le partage nginx exige un port public 80 ou 443.")
        if transport not in ("websocket", "httpupgrade", "xhttp", "grpc"):
            errors.append("Le partage nginx exige un transport HTTP (ws, httpupgrade, xhttp, grpc).")
        if security == "reality":
            errors.append("REALITY ne peut pas etre partage derriere nginx.")
        if public_port == 4443:
            errors.append("Port public invalide.")
        if not path or path == "/":
            errors.append("Un PATH dedie (different de /) est obligatoire pour le partage nginx.")
    elif expose not in ("direct",):
        errors.append("Mode d'exposition invalide (direct ou nginx).")
    if security == "tls":
        cert = str(data.get("cert") or store.NGINX_CERT)
        key = str(data.get("key") or store.NGINX_KEY)
        if not cert or not key:
            errors.append("Certificat et cle TLS requis.")
    if security == "reality":
        if transport not in ("raw", "xhttp", "grpc"):
            errors.append("REALITY n'est compatible qu'avec RAW, XHTTP et gRPC.")
        if proto not in ("vless", "vmess", "trojan", "shadowsocks", "http"):
            errors.append("REALITY non supporte pour ce protocole.")
        if not extra.get("target") or not extra.get("server_names"):
            errors.append("REALITY exige target (ex: www.microsoft.com:443) et server_names.")
        if not extra.get("private_key"):
            priv, pub = reality_keypair()
            extra["private_key"] = priv
            extra["public_key"] = pub
        if not extra.get("short_ids"):
            extra["short_ids"] = [secrets.token_hex(4)]
    if proto == "wireguard":
        if not extra.get("secret_key"):
            priv, pub = wg_keypair()
            extra["secret_key"] = priv
            extra["public_key"] = pub
        if not extra.get("address"):
            extra["address"] = "10.66.66.1/24"
    if proto == "masque" and not extra.get("address"):
        extra["address"] = ["10.10.10.1/24"]
    if proto == "hysteria" and int(extra.get("version", 2)) != 2:
        errors.append("Xray ne prend en charge que Hysteria 2.")
    flow = str(data.get("flow", "") or "").strip()
    if flow:
        if proto != "vless" or transport != "raw" or security not in ("tls", "reality"):
            errors.append("flow XTLS Vision: uniquement VLESS + RAW + TLS/REALITY.")
        elif flow != "xtls-rprx-vision":
            errors.append("flow inconnu (utiliser xtls-rprx-vision).")
    norm = {
        "name": name, "protocol": proto, "transport": transport, "security": security,
        "listen": listen, "port": port, "path": path,
        "host": str(data.get("host", "") or "").strip(),
        "sni": str(data.get("sni", "") or "").strip(),
        "domain": str(data.get("domain", "") or "").strip(),
        "cert": str(data.get("cert", "") or (store.NGINX_CERT if security == "tls" else "")).strip(),
        "key": str(data.get("key", "") or (store.NGINX_KEY if security == "tls" else "")).strip(),
        "flow": flow,
        "extra": extra,
        "expose": expose, "public_port": public_port,
    }
    # Unicite du nom et des chemins partages sur un meme port public.
    existing_list = configs if configs is not None else store.query("SELECT * FROM configs")
    for c in existing_list:
        if existing and c["id"] == existing["id"]:
            continue
        if c["name"] == name:
            errors.append("Une configuration porte deja ce nom.")
        if expose == "nginx" and c["expose"] == "nginx" and int(c["public_port"]) == public_port \
                and c["path"] == path:
            errors.append("Le PATH %s est deja utilise sur le port %s." % (path, public_port))
    return (len(errors) == 0), errors, norm


def _inbound_port(cfg):
    return int(cfg["port"])


def _client_email(cfg, username):
    return "%s@%s" % (username, cfg["protocol"])


def _tts(cfg, clients):
    """Construit settings + streamSettings de l'inbound Xray d'une configuration."""
    proto = cfg["protocol"]
    transport = cfg["transport"]
    security = cfg["security"]
    extra = open_extra(cfg)
    settings = {}
    active = [c for c in clients if c.get("status", "active") == "active"]
    if proto == "vless":
        arr = []
        for c in active:
            item = {"id": c["secret"], "email": _client_email(cfg, c["username"])}
            if cfg.get("flow") == "xtls-rprx-vision" and transport == "raw" and security in ("tls", "reality"):
                item["flow"] = "xtls-rprx-vision"
            arr.append(item)
        settings = {"decryption": "none", "clients": arr}
    elif proto == "vmess":
        settings = {"clients": [
            {"id": c["secret"], "alterId": 0, "email": _client_email(cfg, c["username"])}
            for c in active
        ]}
    elif proto == "trojan":
        settings = {"clients": [
            {"password": c["secret"], "email": _client_email(cfg, c["username"])}
            for c in active
        ], "udp": True}
    elif proto == "shadowsocks":
        method = extra.get("method", "aes-128-gcm")
        settings = {
            "clients": [
                {"method": method, "password": c["secret"], "email": _client_email(cfg, c["username"])}
                for c in active
            ],
            "network": extra.get("network", "tcp,udp"),
        }
    elif proto == "socks":
        settings = {"auth": "password", "accounts": [
            {"user": c["username"], "pass": c["secret"]} for c in active
        ], "udp": True}
    elif proto == "http":
        settings = {"accounts": [
            {"user": c["username"], "pass": c["secret"]} for c in active
        ]}
    elif proto == "wireguard":
        peers = []
        for c in active:
            try:
                sec = json.loads(c.get("secret") or "{}")
            except Exception:
                sec = {}
            if not sec.get("public_key"):
                continue
            peers.append({
                "publicKey": sec["public_key"],
                "allowedIPs": [sec.get("address", "10.66.66.2/32")],
                "email": _client_email(cfg, c["username"]),
                "level": 0,
            })
        settings = {"secretKey": extra["secret_key"], "peers": peers, "mtu": int(extra.get("mtu", 1420))}
    elif proto == "hysteria":
        settings = {"version": 2, "users": [
            {"auth": c["secret"], "email": _client_email(cfg, c["username"]), "level": 0}
            for c in active
        ]}
    elif proto == "masque":
        settings = {
            "users": [
                {"email": c["username"], "pass": c["secret"], "level": 0} for c in active
            ],
            "address": extra.get("address") if isinstance(extra.get("address"), list)
            else [extra.get("address", "10.10.10.1/24")],
            "mtu": int(extra.get("mtu", 1280)),
        }
    elif proto == "tunnel":
        settings = {
            "allowedNetwork": extra.get("network", "tcp"),
            "rewriteAddress": extra.get("address", "127.0.0.1"),
            "rewritePort": int(extra.get("rewrite_port", 0)),
        }
    stream = {"network": transport, "security": security}
    if transport == "websocket":
        ws = {"path": cfg["path"] or "/"}
        if cfg.get("host"):
            ws["host"] = cfg["host"]
            ws["headers"] = {"Host": cfg["host"]}
        stream["wsSettings"] = ws
    elif transport == "httpupgrade":
        up = {"path": cfg["path"] or "/"}
        if cfg.get("host"):
            up["host"] = cfg["host"]
        stream["httpupgradeSettings"] = up
    elif transport == "xhttp":
        xh = {"path": cfg["path"] or "/", "mode": extra.get("xhttp_mode", "auto")}
        if cfg.get("host"):
            xh["host"] = cfg["host"]
        stream["xhttpSettings"] = xh
    elif transport == "grpc":
        stream["grpcSettings"] = {
            "serviceName": cfg["path"] or cfg["name"],
            "multiMode": bool(extra.get("grpc_multimode", False)),
        }
    elif transport == "mkcp":
        stream["kcpSettings"] = {
            "mtu": int(extra.get("mtu", 1350)),
            "tti": 50, "uplinkCapacity": 5, "downlinkCapacity": 20,
            "congestion": False, "readBufferSize": 2, "writeBufferSize": 2,
            "header": {"type": extra.get("kcp_header", "none")},
            "seed": extra.get("seed", ""),
        }
    elif transport == "hysteria":
        stream["hysteriaSettings"] = {"version": 2, "auth": extra.get("auth", "")}
    elif transport == "masque":
        stream["masqueSettings"] = {"path": cfg["path"] or "/masque"}
    if security == "tls":
        cert = cfg.get("cert") or store.NGINX_CERT
        key = cfg.get("key") or store.NGINX_KEY
        tls = {
            "certificates": [{"certificateFile": cert, "keyFile": key}],
            "alpn": ["h2", "http/1.1"],
            "minVersion": "1.2",
        }
        if cfg.get("sni"):
            tls["serverName"] = cfg["sni"]
        if extra.get("alpn"):
            tls["alpn"] = extra["alpn"]
        stream["tlsSettings"] = tls
    if security == "reality":
        stream["realitySettings"] = {
            "show": False,
            "target": extra.get("target", ""),
            "xver": int(extra.get("xver", 0)),
            "serverNames": extra.get("server_names", []),
            "privateKey": extra.get("private_key", ""),
            "shortIds": extra.get("short_ids", [""]),
        }
    return settings, stream


def render_xray_config(configs, clients_by_config, base=None):
    """Genere le document JSON complet de Xray."""
    base = base or {}
    inbounds = [{
        "listen": "127.0.0.1", "port": 10085, "protocol": "dokodemo-door",
        "settings": {"address": "127.0.0.1"}, "tag": "api",
    }]
    for cfg in configs:
        if not int(cfg.get("enabled", 1)):
            continue
        clients = clients_by_config.get(cfg["id"], [])
        settings, stream = _tts(cfg, clients)
        ib = {
            "listen": cfg["listen"], "port": _inbound_port(cfg),
            "protocol": cfg["protocol"], "settings": settings,
            "tag": "in-%d-%s" % (cfg["id"], "".join(ch if ch.isalnum() else "-" for ch in cfg["name"])),
        }
        if cfg["protocol"] != "wireguard":
            ib["streamSettings"] = stream
        if cfg["protocol"] in ("vless", "vmess", "trojan"):
            ib["sniffing"] = {"enabled": True, "destOverride": ["http", "tls", "quic"]}
        inbounds.append(ib)
    dns = base.get("dns") or {
        "servers": ["1.1.1.1", "1.0.0.1", "8.8.8.8", "8.8.4.4", "9.9.9.9"],
        "tag": "dns-in",
    }
    outbounds = base.get("outbounds") or [{"protocol": "freedom", "settings": {}}]
    routing = base.get("routing") or {"rules": [
        {"type": "field", "ip": ["0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8",
                                 "169.254.0.0/16", "172.16.0.0/12", "192.168.0.0/16",
                                 "::1/128", "fc00::/7", "fe80::/10"], "outboundTag": "blocked"},
        {"type": "field", "inboundTag": ["api"], "outboundTag": "api"},
        {"type": "field", "protocol": ["bittorrent"], "outboundTag": "blocked"},
    ]}
    doc = {
        "log": base.get("log") or {"access": "/var/log/xray/access.log",
                                   "error": "/var/log/xray/error.log", "loglevel": "warning"},
        "dns": dns,
        "inbounds": inbounds,
        "outbounds": outbounds,
        "routing": routing,
        "stats": {},
        "api": {"services": ["StatsService"], "tag": "api"},
        "policy": {
            "levels": {"0": {"statsUserUplink": True, "statsUserDownlink": True}},
            "system": {"statsInboundUplink": True, "statsInboundDownlink": True,
                       "statsOutboundUplink": True, "statsOutboundDownlink": True},
        },
    }
    return doc


def validate_xray_doc(doc):
    """Controle structurel local du document Xray (sans le binaire Linux)."""
    errs = []
    if not isinstance(doc, dict):
        return ["document non objet"]
    tags = set()
    ports = []
    for ib in doc.get("inbounds", []):
        proto = ib.get("protocol")
        if proto not in ("vless", "vmess", "trojan", "shadowsocks", "socks", "http",
                         "wireguard", "hysteria", "masque", "tunnel", "dokodemo-door"):
            errs.append("protocole inbound invalide: %s" % proto)
        if re_tag(ib.get("tag")) in tags:
            errs.append("tag duplique: %s" % ib.get("tag"))
        tags.add(re_tag(ib.get("tag")))
        port = ib.get("port")
        if not isinstance(port, int) or not (1 <= port <= 65535):
            errs.append("port invalide: %s" % port)
        ports.append((ib.get("listen", "0.0.0.0"), port, proto))
        if proto != "wireguard" and proto != "dokodemo-door":
            ss = ib.get("streamSettings") or {}
            method = ss.get("network")
            if method not in ("raw", "xhttp", "xdrive", "mkcp", "grpc", "websocket",
                              "httpupgrade", "hysteria", "masque", "none"):
                errs.append("transport invalide: %s" % method)
            if ss.get("security") not in ("none", "tls", "reality"):
                errs.append("securite invalide: %s" % ss.get("security"))
            if ss.get("security") == "reality" and method not in ("raw", "xhttp", "grpc"):
                errs.append("REALITY incompatible avec %s" % method)
    return errs


def re_tag(tag):
    return str(tag or "")


def server_host(cfg=None, domain=None):
    d = domain or store.get_setting("domain", "") or ""
    if not d:
        try:
            with open("/etc/xray/domain") as f:
                d = f.read().strip()
        except Exception:
            d = ""
    return (cfg or {}).get("domain") or d or (cfg or {}).get("sni") or (cfg or {}).get("host") or "127.0.0.1"


def _public_port(cfg):
    if cfg.get("expose") == "nginx":
        return int(cfg.get("public_port") or 443)
    return int(cfg["port"])


def _transport_query(cfg, extra):
    t = cfg["transport"]
    q = {}
    if t == "websocket":
        q["type"] = "ws"
        q["path"] = cfg.get("path") or "/"
        if cfg.get("host"):
            q["host"] = cfg["host"]
    elif t == "httpupgrade":
        q["type"] = "httpupgrade"
        q["path"] = cfg.get("path") or "/"
        if cfg.get("host"):
            q["host"] = cfg["host"]
    elif t == "xhttp":
        q["type"] = "xhttp"
        q["path"] = cfg.get("path") or "/"
        q["mode"] = extra.get("xhttp_mode", "auto")
        if cfg.get("host"):
            q["host"] = cfg["host"]
    elif t == "grpc":
        q["type"] = "grpc"
        q["serviceName"] = cfg.get("path") or cfg["name"]
        q["mode"] = "multi" if extra.get("grpc_multimode") else "gun"
    elif t == "mkcp":
        q["type"] = "kcp"
        q["headerType"] = extra.get("kcp_header", "none")
        if extra.get("seed"):
            q["seed"] = extra["seed"]
    else:
        q["type"] = "tcp"
    return q


def _query(params):
    parts = []
    for k, v in params.items():
        if v is None or v == "":
            continue
        parts.append("%s=%s" % (k, str(v)))
    return "&".join(parts)


def build_links(cfg, client, domain=None):
    """Retourne un dict de liens/config de connexion pour un compte."""
    proto = cfg["protocol"]
    security = cfg["security"]
    extra = open_extra(cfg)
    host = server_host(cfg, domain)
    port = _public_port(cfg)
    name = client["username"]
    sec = client.get("secret") or ""
    q = _transport_query(cfg, extra)
    out = {}
    if proto == "vless":
        q.update({"encryption": "none", "security": security})
        if security == "tls":
            q["sni"] = cfg.get("sni") or host
            q["fp"] = "chrome"
        if security == "reality":
            q["sni"] = extra.get("server_name") or (extra.get("server_names") or [host])[0]
            q["fp"] = "chrome"
            q["pbk"] = extra.get("public_key", "")
            q["sid"] = (extra.get("short_ids") or [""])[0]
            q["spx"] = "/"
        if cfg.get("flow") and cfg["transport"] == "raw" and security in ("tls", "reality"):
            q["flow"] = "xtls-rprx-vision"
        out["link"] = "vless://%s@%s:%d?%s#%s" % (sec, host, port, _query(q), name)
    elif proto == "vmess":
        net = q.get("type", "tcp")
        if net == "tcp":
            net = "tcp"
        vj = {"v": "2", "ps": name, "add": host, "port": str(port), "id": sec,
              "aid": "0", "scy": "auto", "net": net, "type": "none",
              "host": q.get("host", ""), "path": q.get("path", q.get("serviceName", "")),
              "tls": "tls" if security in ("tls", "reality") else "",
              "sni": (cfg.get("sni") or host) if security == "tls" else (q.get("sni") or "")}
        if security == "reality":
            vj["tls"] = "reality"
            vj["sni"] = extra.get("server_name") or (extra.get("server_names") or [host])[0]
            vj["fp"] = "chrome"
            vj["pbk"] = extra.get("public_key", "")
            vj["sid"] = (extra.get("short_ids") or [""])[0]
            vj["spx"] = "/"
        if net == "grpc":
            vj["path"] = q.get("serviceName", "")
        out["link"] = "vmess://" + base64.b64encode(
            json.dumps(vj, separators=(",", ":")).encode()).decode()
    elif proto == "trojan":
        q.update({"security": security if security != "none" else "none"})
        if security == "tls":
            q["sni"] = cfg.get("sni") or host
            q["fp"] = "chrome"
        if security == "reality":
            q["sni"] = extra.get("server_name") or (extra.get("server_names") or [host])[0]
            q["pbk"] = extra.get("public_key", "")
            q["sid"] = (extra.get("short_ids") or [""])[0]
        out["link"] = "trojan://%s@%s:%d?%s#%s" % (sec, host, port, _query(q), name)
    elif proto == "shadowsocks":
        method = extra.get("method", "aes-128-gcm")
        userinfo = base64.urlsafe_b64encode(("%s:%s" % (method, sec)).encode()).decode().rstrip("=")
        qq = {"type": q.get("type")}
        if "path" in q:
            qq["path"] = q["path"]
        if "host" in q:
            qq["host"] = q["host"]
        if "serviceName" in q:
            qq["serviceName"] = q["serviceName"]
        if security == "tls":
            qq["security"] = "tls"
            qq["sni"] = cfg.get("sni") or host
        out["link"] = "ss://%s@%s:%d/?%s#%s" % (userinfo, host, port, _query(qq), name)
        out["method"] = method
        out["password"] = sec
    elif proto == "socks":
        out["host"] = host
        out["port"] = port
        out["username"] = name
        out["password"] = sec
        out["link"] = "socks://%s:%s@%s:%d#%s" % (
            name, sec, host, port, name)
    elif proto == "http":
        out["host"] = host
        out["port"] = port
        out["username"] = name
        out["password"] = sec
        out["link"] = "http://%s:%s@%s:%d" % (name, sec, host, port)
    elif proto == "wireguard":
        try:
            secj = json.loads(sec)
        except Exception:
            secj = {}
        addr = secj.get("address", "10.66.66.2/32")
        out["address"] = addr
        out["private_key"] = secj.get("private_key", "")
        out["public_key"] = extra.get("public_key", "")
        out["preshared_key"] = secj.get("preshared_key", "")
        out["allowed_ips"] = secj.get("allowed_ips", "0.0.0.0/0, ::/0")
        out["endpoint"] = "%s:%d" % (host, port)
        out["config"] = (
            "[Interface]\nPrivateKey = %s\nAddress = %s\nDNS = 1.1.1.1\n\n"
            "[Peer]\nPublicKey = %s\nPresharedKey = %s\nEndpoint = %s:%d\n"
            "AllowedIPs = 0.0.0.0/0, ::/0\nPersistentKeepalive = 25\n" % (
                secj.get("private_key", ""), addr, extra.get("public_key", ""),
                secj.get("preshared_key", ""), host, port)
        )
    elif proto == "hysteria":
        out["link"] = "hysteria2://%s@%s:%d/?sni=%s#%s" % (
            sec, host, port, cfg.get("sni") or host, name)
        out["password"] = sec
    elif proto == "masque":
        out["host"] = host
        out["port"] = port
        out["path"] = cfg.get("path") or "/masque"
        out["username"] = name
        out["password"] = sec
        out["sni"] = cfg.get("sni") or host
        out["link"] = "masque://%s:%s@%s:%d?path=%s&sni=%s#%s" % (
            name, sec, host, port, cfg.get("path") or "/masque", cfg.get("sni") or host, name)
    elif proto == "tunnel":
        out["host"] = host
        out["port"] = port
    return out


def default_configs():
    """Configurations par defaut alignees sur la carte des ports du projet."""
    def cfg(name, proto, transport, security, port, path, expose=True, public_port=443,
            extra=None, flow=""):
        return {
            "name": name, "protocol": proto, "transport": transport, "security": security,
            "listen": "127.0.0.1" if expose else "0.0.0.0", "port": port, "path": path,
            "host": "", "sni": "", "domain": "", "cert": store.NGINX_CERT, "key": store.NGINX_KEY,
            "flow": flow, "extra": extra or {}, "expose": "nginx" if expose else "direct",
            "public_port": public_port if expose else 0, "enabled": 1,
        }
    return [
        cfg("vless-ws", "vless", "websocket", "tls", 14016, "/vless"),
        cfg("vmess-ws", "vmess", "websocket", "tls", 23456, "/vmess"),
        cfg("trojan-ws", "trojan", "websocket", "tls", 25432, "/trws"),
        cfg("shadowsocks-ws", "shadowsocks", "websocket", "tls", 30300, "/ssws"),
        cfg("vless-grpc", "vless", "grpc", "tls", 24456, "vless-grpc"),
        cfg("vmess-grpc", "vmess", "grpc", "tls", 31234, "vmess-grpc"),
        cfg("trojan-grpc", "trojan", "grpc", "tls", 33456, "trojan-grpc"),
        cfg("shadowsocks-grpc", "shadowsocks", "grpc", "tls", 30310, "ss-grpc"),
    ]
