"""CONTINENT TUNNEL - configurations multiples (Xray) : creation, edition, PATH, ports."""
import json

import ports_core
import store
import xray_conf
import xray_core
from store import now


def _transport_proto(proto, transport):
    if proto in ("hysteria", "masque", "wireguard") or transport in ("hysteria", "masque", "mkcp"):
        return "udp"
    return "tcp"


def list_configs(include_disabled=True):
    sql = "SELECT * FROM configs"
    if not include_disabled:
        sql += " WHERE enabled=1"
    sql += " ORDER BY protocol, id"
    rows = store.query(sql)
    for r in rows:
        r["extra"] = xray_conf.open_extra(r)
        r["clients"] = store.query_one(
            "SELECT COUNT(*) AS n FROM clients WHERE config_id=?", (r["id"],))["n"]
        r["transport_proto"] = _transport_proto(r["protocol"], r["transport"])
    return rows


def get_config(cid):
    r = store.query_one("SELECT * FROM configs WHERE id=?", (int(cid),))
    if r:
        r["extra"] = xray_conf.open_extra(r)
    return r


def describe_applied(cfg):
    """Affichage de la valeur reellement appliquee (port, path, etc.)."""
    if not cfg:
        return ""
    host = xray_conf.server_host(cfg)
    if cfg["expose"] == "nginx":
        pub = "%s://%s:%d%s" % ("https" if int(cfg["public_port"]) == 443 else "http",
                                host, int(cfg["public_port"]), cfg["path"] or "/")
        return "%s (nginx -> 127.0.0.1:%d)" % (pub, int(cfg["port"]))
    return "%s:%d (%s)" % (cfg["listen"], int(cfg["port"]), cfg["protocol"])


def _own_xray_ports():
    """Ports deja ecoutes par NOTRE Xray (config active) : pas un conflit externe."""
    ports = set()
    try:
        with open(store.XRAY_CONFIG, "r", encoding="utf-8") as f:
            doc = json.load(f)
        for ib in doc.get("inbounds") or []:
            try:
                ports.add(int(ib.get("port")))
            except (TypeError, ValueError):
                continue
    except Exception:
        pass
    return ports


def _check_ports(cfg, exclude_id=None):
    proto_net = _transport_proto(cfg["protocol"], cfg["transport"])
    own_ports = _own_xray_ports()

    def _external(conflicts):
        # Un socket en ecoute sur un port deja servi par notre propre Xray
        # (restauration sur le meme serveur) n'est pas un conflit.
        out = []
        for c in conflicts:
            if (str(c.get("service", "")).startswith("socket en ecoute")
                    and int(c.get("port") or 0) in own_ports):
                continue
            out.append(c)
        return out

    if cfg["expose"] == "nginx":
        # Le port local ne doit pas etre pris par un autre service.
        local = ports_core.find_conflicts(cfg["port"], proto_net, cfg["listen"],
                                          exclude_config_id=exclude_id)
        local = [c for c in _external(local) if not c["service"].startswith("nginx")]
        if local:
            return local
        # Le port public est tenu par nginx (partage par chemin autorise).
        return []
    conflicts = ports_core.find_conflicts(cfg["port"], proto_net, cfg["listen"],
                                          exclude_config_id=exclude_id)
    bad = [c for c in _external(conflicts) if not (c.get("can_share") and cfg["expose"] == "nginx")]
    return bad


def create_config(data, actor="system", role="owner"):
    ok, errs, norm = xray_conf.validate_config(data)
    if not ok:
        return False, " ".join(errs)
    conflicts = _check_ports(norm)
    if conflicts:
        names = ", ".join("%s (%d/%s)" % (c["service"], c["port"], c["proto"]) for c in conflicts)
        return False, ("Conflit de port sur %d/%s: %s. Choisissez un autre port ou "
                       "utilisez le partage nginx si le port public convient." %
                       (norm["port"], _transport_proto(norm["protocol"], norm["transport"]), names))
    with store.transaction() as con:
        con.execute(
            "INSERT INTO configs(name,protocol,transport,security,listen,port,path,host,sni,"
            "domain,cert,key,flow,extra,expose,public_port,enabled,created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1,?)",
            (norm["name"], norm["protocol"], norm["transport"], norm["security"], norm["listen"],
             norm["port"], norm["path"], norm["host"], norm["sni"], norm["domain"],
             norm["cert"], norm["key"], norm["flow"], json.dumps(norm["extra"]),
             norm["expose"], norm["public_port"], now()))
        cid = con.execute("SELECT last_insert_rowid() AS id").fetchone()[0]
    ok, msg = xray_core.apply()
    if not ok:
        with store.transaction() as con:
            con.execute("DELETE FROM configs WHERE id=?", (cid,))
        return False, msg
    store.audit(actor, role, "config_create", norm["name"], "ok", describe_applied(get_config(cid)))
    return True, {"id": cid, "message": "Configuration %s creee et appliquee: %s" %
                  (norm["name"], describe_applied(get_config(cid)))}


def update_config(cid, data, actor="system", role="owner"):
    existing = get_config(cid)
    if not existing:
        return False, "Configuration introuvable."
    merged = dict(existing)
    merged.update({k: v for k, v in data.items() if k not in ("id", "extra")})
    if "extra" in data:
        ex = xray_conf.open_extra(existing)
        if isinstance(data["extra"], dict):
            ex.update(data["extra"])
        merged["extra"] = ex
    else:
        merged["extra"] = xray_conf.open_extra(existing)
    ok, errs, norm = xray_conf.validate_config(merged, existing=existing)
    if not ok:
        return False, " ".join(errs)
    conflicts = _check_ports(norm, exclude_id=cid)
    if conflicts:
        names = ", ".join("%s (%d/%s)" % (c["service"], c["port"], c["proto"]) for c in conflicts)
        return False, "Conflit de port: %s." % names
    with store.transaction() as con:
        con.execute(
            "UPDATE configs SET name=?,protocol=?,transport=?,security=?,listen=?,port=?,path=?,"
            "host=?,sni=?,domain=?,cert=?,key=?,flow=?,extra=?,expose=?,public_port=? WHERE id=?",
            (norm["name"], norm["protocol"], norm["transport"], norm["security"], norm["listen"],
             norm["port"], norm["path"], norm["host"], norm["sni"], norm["domain"],
             norm["cert"], norm["key"], norm["flow"], json.dumps(norm["extra"]),
             norm["expose"], norm["public_port"], int(cid)))
    ok, msg = xray_core.apply()
    if not ok:
        # Retablit la configuration precedente.
        ex = existing["extra"]
        with store.transaction() as con:
            con.execute(
                "UPDATE configs SET name=?,protocol=?,transport=?,security=?,listen=?,port=?,path=?,"
                "host=?,sni=?,domain=?,cert=?,key=?,flow=?,extra=?,expose=?,public_port=? WHERE id=?",
                (existing["name"], existing["protocol"], existing["transport"], existing["security"],
                 existing["listen"], existing["port"], existing["path"], existing["host"],
                 existing["sni"], existing["domain"], existing["cert"], existing["key"],
                 existing["flow"], json.dumps(ex), existing["expose"], existing["public_port"],
                 int(cid)))
        xray_core.apply()
        return False, msg
    store.audit(actor, role, "config_update", norm["name"], "ok", describe_applied(get_config(cid)))
    return True, "Configuration %s mise a jour: %s" % (norm["name"], describe_applied(get_config(cid)))


def set_path(cid, new_path, actor="system", role="owner"):
    """Change le PATH d'une configuration.

    Les comptes restent attaches a la meme configuration (meme inbound), seul
    le chemin change. Les clients doivent donc utiliser le nouveau PATH.
    Retourne l'impact pour information.
    """
    existing = get_config(cid)
    if not existing:
        return False, "Configuration introuvable."
    n = store.query_one("SELECT COUNT(*) AS n FROM clients WHERE config_id=?", (int(cid),))["n"]
    old = existing["path"]
    ok, msg = update_config(cid, {"path": new_path}, actor=actor, role=role)
    if not ok:
        return False, msg
    return True, ("PATH de %s change: %s -> %s. %d compte(s) conserve(s) leur identifiant; "
                  "ils doivent utiliser le nouveau PATH." %
                  (existing["name"], old or "(vide)", new_path or "(vide)", n))


def toggle_config(cid, enabled, actor="system", role="owner"):
    existing = get_config(cid)
    if not existing:
        return False, "Configuration introuvable."
    if enabled and not existing["enabled"]:
        conflicts = _check_ports(existing, exclude_id=int(cid))
        if conflicts:
            return False, "Reactivation impossible: conflit de port."
    with store.transaction() as con:
        con.execute("UPDATE configs SET enabled=? WHERE id=?", (1 if enabled else 0, int(cid)))
    ok, msg = xray_core.apply()
    if not ok:
        with store.transaction() as con:
            con.execute("UPDATE configs SET enabled=? WHERE id=?",
                        (existing["enabled"], int(cid)))
        return False, msg
    state = "activee" if enabled else "desactivee"
    store.audit(actor, role, "config_toggle", existing["name"], "ok", state)
    return True, "Configuration %s %s." % (existing["name"], state)


def delete_config(cid, force=False, actor="system", role="owner"):
    existing = get_config(cid)
    if not existing:
        return False, "Configuration introuvable."
    n = store.query_one("SELECT COUNT(*) AS n FROM clients WHERE config_id=?", (int(cid),))["n"]
    if n and not force:
        return False, ("Cette configuration contient %d compte(s). Supprimez-les ou utilisez "
                       "la suppression forcee (ils seront supprimes du moteur)." % n)
    with store.transaction() as con:
        con.execute("DELETE FROM clients WHERE config_id=?", (int(cid),))
        con.execute("DELETE FROM configs WHERE id=?", (int(cid),))
    ok, msg = xray_core.apply()
    if not ok:
        return False, msg
    store.audit(actor, role, "config_delete", existing["name"], "ok", "comptes supprimes: %d" % n)
    return True, "Configuration %s supprimee (%d compte(s))." % (existing["name"], n)
