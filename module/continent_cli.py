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
    dom = core.sync_domain_setting()
    print("base: %s" % store.DB_PATH)
    print("configs: %d" % store.query_one("SELECT COUNT(*) AS n FROM configs")["n"])
    print("domain: %s" % (dom or "(non defini)"))


def _license_ok():
    try:
        import license_core
        ok, res = license_core.guard(force_remote=False)
    except Exception as exc:
        return False, "Licence non verifiable: %s" % exc
    if not ok:
        return False, res.get("message") or "Licence invalide."
    return True, ""


def cmd_apply():
    store.init_db()
    ok, msg = xray_core.apply()
    print(("OK: " if ok else "ECHEC: ") + str(msg))
    return 0 if ok else 1


def cmd_domain(args):
    store.init_db()
    dom = core.sync_domain_setting()
    if args and args[0] == "set" and len(args) > 1:
        ok, msg = core.set_domain(OWNER, args[1])
        print(("OK: " if ok else "ECHEC: ") + str(msg))
        return 0 if ok else 1
    print(dom or "")
    return 0 if dom else 1


def cmd_cert(args):
    store.init_db()
    import cert_core
    sub = args[0] if args else "status"
    if sub == "status":
        info = cert_core.cert_info()
        print(json.dumps(info, indent=2, ensure_ascii=False))
        return 0 if info.get("valid") else 1
    if sub == "issue" or sub == "ensure":
        ok, msg = core.cert_ensure(OWNER, args[1] if len(args) > 1 else None)
        print(("OK: " if ok else "ECHEC: ") + str(msg))
        return 0 if ok else 1
    if sub == "renew":
        ok, msg = core.cert_renew(OWNER)
        print(("OK: " if ok else "ECHEC: ") + str(msg))
        return 0 if ok else 1
    print("Usage: cert status|issue|ensure|renew")
    return 2


def cmd_expire():
    store.init_db()
    res = core.cleanup_expired("cron")
    over = xray_core.refresh_traffic()
    print(json.dumps({"expired": res, "suspended_quota": over}, ensure_ascii=False, default=str))
    return 0


def cmd_license(args):
    store.init_db()
    import license_core
    sub = args[0] if args else "status"
    if sub in ("check", "validate"):
        res = license_core.check(force_remote=True)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("valid") else 1
    if sub == "status":
        res = license_core.cached_status()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("valid") else 1
    if sub == "auto-uninstall":
        res = license_core.check(force_remote=True)
        ok, msg = license_core.maybe_auto_uninstall(res, dry_run="--dry-run" in args)
        print(json.dumps({"done": ok, "message": msg, "status": res.get("status"),
                          "uninstall_due": res.get("uninstall_due")}, ensure_ascii=False))
        return 0 if ok else 1
    print("Usage: license status|check|auto-uninstall [--dry-run]")
    return 2


def cmd_auto_update():
    store.init_db()
    import update_core
    lines = []
    ok, msg = update_core.auto_update(log=lines)
    print(json.dumps({"ok": ok, "message": msg, "installed": update_core.installed_version()},
                     ensure_ascii=False))
    return 0 if ok else 1


def cmd_update_status():
    import update_core
    print(json.dumps(update_core.status(fetch=True), ensure_ascii=False, indent=2))
    return 0


def cmd_status():
    ok, st = core.system_status(OWNER)
    print(json.dumps(st, indent=2, ensure_ascii=False, default=str))
    return 0


def cmd_accounts(args):
    ok_l, msg_l = _license_ok()
    if not ok_l:
        print("ECHEC: " + msg_l)
        return 1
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
    if cmd == "license":
        return cmd_license(args[1:])
    if cmd == "auto-update":
        return cmd_auto_update()
    if cmd == "update-status":
        return cmd_update_status()
    if cmd == "domain":
        return cmd_domain(args[1:])
    if cmd == "cert":
        return cmd_cert(args[1:])
    if cmd == "accounts":
        return cmd_accounts(args)
    if cmd == "backup" or cmd.startswith("backup-"):
        return cmd_backup(args)
    print("Commande inconnue: %s" % cmd)
    return 2


if __name__ == "__main__":
    sys.exit(main())
