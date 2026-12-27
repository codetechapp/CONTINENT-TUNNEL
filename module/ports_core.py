"""CONTINENT TUNNEL - gestion des ports, conflits et pare-feu.

Distingue :
- port configure (base de donnees / services de base)
- regle de pare-feu (calculee)
- port reellement en ecoute (ss, quand disponible)
"""
import ipaddress
import os
import subprocess

import store

PROTO_TCP = "tcp"
PROTO_UDP = "udp"


def _norm_listen(addr):
    addr = (addr or "127.0.0.1").strip()
    if addr in ("*", "0.0.0.0", ""):
        return "0.0.0.0"
    if addr in ("::", "[::]"):
        return "::"
    return addr


def addresses_overlap(a, b):
    a = _norm_listen(a)
    b = _norm_listen(b)
    if a == b:
        return True
    if a in ("0.0.0.0", "::") or b in ("0.0.0.0", "::"):
        return True
    try:
        ia = ipaddress.ip_address(a)
        ib = ipaddress.ip_address(b)
        return ia == ib
    except ValueError:
        return a == b


def _ports_of_config(cfg):
    """Ports effectivement utilises par une configuration Xray."""
    out = []
    transport_proto = "tcp"
    if cfg["protocol"] in ("hysteria", "masque") or cfg["transport"] in ("hysteria", "masque") \
            or cfg["transport"] == "mkcp":
        transport_proto = "udp"
    if cfg["protocol"] == "wireguard" or cfg["transport"] == "mkcp":
        transport_proto = "udp"
    if cfg.get("expose") == "nginx":
        # nginx tient le port public en TCP et relaie vers le port local.
        out.append({"port": int(cfg["public_port"] or cfg["port"]), "proto": "tcp",
                    "listen": "0.0.0.0", "service": "nginx -> %s" % cfg["name"], "shared": True})
        out.append({"port": int(cfg["port"]), "proto": "tcp", "listen": cfg["listen"],
                    "service": "Xray %s" % cfg["name"], "shared": False})
    else:
        out.append({"port": int(cfg["port"]), "proto": transport_proto,
                    "listen": cfg["listen"], "service": "Xray %s" % cfg["name"], "shared": False})
        if cfg["transport"] in ("xhttp", "grpc", "websocket", "httpupgrade") and transport_proto == "udp":
            out.append({"port": int(cfg["port"]), "proto": "tcp", "listen": cfg["listen"],
                        "service": "Xray %s (tcp)" % cfg["name"], "shared": False})
    if cfg["security"] == "reality" and transport_proto == "tcp":
        pass
    return out


def dropbear_ports():
    raw = store.get_setting("dropbear_ports", "109,143")
    out = []
    for part in str(raw).split(","):
        try:
            p = int(part.strip())
        except ValueError:
            continue
        if 1 <= p <= 65535:
            out.append(p)
    return out or [109, 143]


def configured_ports(include_configs=True):
    rows = []
    drop = dropbear_ports()
    for p in store.BASE_PORTS:
        if p["service"] == "Dropbear":
            continue
        rows.append(dict(p))
    for p in drop:
        rows.append({"service": "Dropbear", "port": p, "proto": "tcp",
                     "listen": "0.0.0.0", "shared": False})
    if include_configs:
        try:
            for c in store.query("SELECT * FROM configs WHERE enabled=1"):
                for p in _ports_of_config(c):
                    p["config_id"] = c["id"]
                    p["configured"] = True
                    rows.append(p)
        except Exception:
            pass
    return rows


def listening_ports():
    """Retourne les sockets en ecoute via `ss`. Vide si ss indisponible."""
    out = []
    if os.name == "nt":
        return out
    try:
        res = subprocess.run(["ss", "-H", "-lntu"], capture_output=True, text=True, timeout=5)
        if res.returncode != 0:
            return out
        for line in res.stdout.splitlines():
            parts = line.split()
            if len(parts) < 5:
                continue
            proto = parts[0]
            proto = "udp" if proto.startswith("udp") else "tcp"
            local = parts[4]
            if ":" not in local:
                continue
            addr, _, port = local.rpartition(":")
            try:
                port = int(port)
            except ValueError:
                continue
            out.append({"port": port, "proto": proto, "listen": addr.strip("[]") or "0.0.0.0"})
    except Exception:
        return out
    return out


def find_conflicts(port, proto, listen="0.0.0.0", exclude_config_id=None,
                   ignore_service=None, include_configs=True):
    """Retourne la liste des conflits reels (meme port, meme protocole, adresse compatible)."""
    proto = proto.lower()
    listen = _norm_listen(listen)
    conflicts = []
    for entry in configured_ports(include_configs=include_configs):
        if exclude_config_id is not None and entry.get("config_id") == exclude_config_id:
            continue
        if entry["port"] != int(port) or entry["proto"] != proto:
            continue
        if ignore_service and entry.get("service") == ignore_service:
            continue
        if not addresses_overlap(listen, entry.get("listen", "0.0.0.0")):
            continue
        # Le partage nginx/TLS est autorise uniquement pour les configs expose=nginx.
        shared = entry.get("shared") and entry.get("service", "").startswith("nginx")
        conflicts.append({
            "service": entry.get("service"),
            "port": entry["port"],
            "proto": entry["proto"],
            "listen": entry.get("listen"),
            "can_share": bool(shared),
        })
    for sock in listening_ports():
        if sock["port"] != int(port) or sock["proto"] != proto:
            continue
        if not addresses_overlap(listen, sock.get("listen", "0.0.0.0")):
            continue
        if any(c["port"] == port and c["proto"] == proto for c in conflicts):
            continue
        conflicts.append({
            "service": "socket en ecoute (%s)" % sock["listen"],
            "port": sock["port"], "proto": sock["proto"], "listen": sock["listen"],
            "can_share": False,
        })
    return conflicts


def firewall_rules():
    """Calcule les regles nftables/iptables necessaires a partir des ports configures."""
    rules = []
    seen = set()
    for entry in configured_ports(include_configs=True):
        listen = _norm_listen(entry.get("listen"))
        # Les ports locaux (127.0.0.1) ne demandent pas d'ouverture externe.
        if listen in ("127.0.0.1", "::1"):
            continue
        key = (entry["port"], entry["proto"])
        if key in seen:
            continue
        seen.add(key)
        rules.append({
            "port": entry["port"], "proto": entry["proto"],
            "service": entry["service"],
            "command": "iptables -C INPUT -p %s --dport %d -j ACCEPT 2>/dev/null || "
                       "iptables -I INPUT -p %s --dport %d -j ACCEPT" % (
                           entry["proto"], entry["port"], entry["proto"], entry["port"]),
        })
    return rules


def port_table():
    """Vue complete : configure, en ecoute, conflit, pare-feu."""
    listening = listening_ports()
    conf = configured_ports(include_configs=True)
    rows = []
    for entry in conf:
        port = entry["port"]
        proto = entry["proto"]
        in_listen = any(s["port"] == port and s["proto"] == proto for s in listening)
        rows.append({
            "service": entry.get("service"),
            "port": port,
            "proto": proto,
            "listen": entry.get("listen", "0.0.0.0"),
            "configured": True,
            "listening": True if (os.name == "nt" or not listening) and in_listen else in_listen,
            "firewall": _norm_listen(entry.get("listen")) not in ("127.0.0.1", "::1"),
            "config_id": entry.get("config_id"),
        })
    return rows
