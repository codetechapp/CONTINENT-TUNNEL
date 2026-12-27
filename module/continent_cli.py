#!/usr/bin/env python3
"""CONTINENT TUNNEL - CLI d'administration et taches planifiees.

Usage :
  continent_cli.py expire                 # expire les comptes et suspend les quotas
  continent_cli.py apply                  # regenere la config Xray + routes nginx
  continent_cli.py init                   # cree la base et les configurations par defaut
  continent_cli.py status                 # etat JSON (services, comptes, configs)
  continent_cli.py backup-create [--passphrase MDP] [--note TEXTE]
  continent_cli.py backup-list
  continent_cli.py backup-restore CHEMIN [--passphrase MDP]
  continent_cli.py accounts [--proto P] [--search TEXTE]
  continent_cli.py help
"""
import json
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
for _p in (os.path.join(os.path.dirname(BASE_DIR), "menu"), BASE_DIR, "/opt/continent/lib",
           os.environ.get("CONTINENT_LIB", "")):
    if _p and os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import backup_core
import continent_core as core
import store
import xray_core

OWNER = {"username": "cli", "role": "owner", "status": "active"}


def _arg(args, name, default=None):
    if name in args:
        i = args.index(name)
        if i + 1 < len(args):
            return args[i + 1]
    return default


def cmd_init():
    store.init_db()
    xray_core.ensure_defaults()
    print("base: %s" % store.DB_PATH)
    print("configs: %d" % store.query_one("SELECT COUNT(*) AS n FROM configs")["n"])


def cmd_apply():
    store.init_db()
    ok, msg = xray_core.apply()
    print(("OK: " if ok else "ECHEC: ") + str(msg))
    return 0 if ok else 1


def cmd_expire():
    store.init_db()
    res = core.cleanup_expired("cron")
    over = xray_core.refresh_traffic()
    print(json.dumps({"expired": res, "suspended_quota": over}, ensure_ascii=False, default=str))
    return 0


def cmd_status():
    ok, st = core.system_status(OWNER)
    print(json.dumps(st, indent=2, ensure_ascii=False, default=str))
    return 0


def cmd_accounts(args):
    proto = _arg(args, "--proto")
    search = _arg(args, "--search")
    ok, rows = core.list_accounts(OWNER, proto=proto, search=search)
    for a in rows or []:
        print("%s/%s | %s | %s | %s j" % (a["proto"], a["username"], a["config_name"] or "-",
                                         a["expiry"], a["remaining_days"]))
    return 0


def cmd_backup(args):
    store.init_db()
    sub = args[1] if len(args) > 1 else "list"
    if sub in ("list", "backup-list"):
        ok, items = backup_core.list_backups(OWNER)
        for b in items or []:
            print("%s | %s | %d Ko%s" % (b["name"], b["modified"], b["size"] // 1024,
                                         " | chiffree" if b["encrypted"] else ""))
        return 0
    if sub in ("create", "backup-create"):
        pw = _arg(args, "--passphrase")
        note = _arg(args, "--note", "")
        ok, info = backup_core.create_backup(OWNER, passphrase=pw, note=note)
        print(json.dumps(info, ensure_ascii=False, default=str))
        return 0 if ok else 1
    if sub in ("restore", "backup-restore"):
        path = None
        for a in args[2:]:
            if not a.startswith("--") and (path is None):
                path = a
        if not path:
            print("Chemin d'archive manquant.")
            return 2
        if not os.path.isabs(path) and not os.path.exists(path):
            path = os.path.join(store.BACKUP_DIR, path)
        pw = _arg(args, "--passphrase")
        ok, rep = backup_core.restore_backup(OWNER, path, passphrase=pw)
        print(json.dumps(rep, ensure_ascii=False, indent=2, default=str))
        return 0 if ok else 1
    print("Sous-commande backup inconnue.")
    return 2


def main():
    args = sys.argv[1:]
    if not args or args[0] == "help":
        print(__doc__)
        return 0
    cmd = args[0]
    if cmd == "init":
        return cmd_init() or 0
    if cmd == "apply":
        return cmd_apply()
    if cmd == "expire":
        return cmd_expire()
    if cmd == "status":
        return cmd_status()
    if cmd == "accounts":
        return cmd_accounts(args)
    if cmd == "backup" or cmd.startswith("backup-"):
        return cmd_backup(args)
    print("Commande inconnue: %s" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
