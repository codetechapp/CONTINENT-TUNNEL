"""CONTINENT TUNNEL - versions et mises a jour automatiques sures.

Distingue : version installee, version disponible, version minimale autorisee,
mise a jour obligatoire. Le telechargement et l'application reels sont faits
par /usr/local/sbin/update (sauvegarde, verification SHA-256, migrations,
controle sante, rollback). Ce module ne lance jamais deux mises a jour en
parallele (verrou fichier).
"""
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime

DEFAULT_SERVER = "https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main"
VERSION_FILE = os.environ.get("CONTINENT_VERSION_FILE", "/opt/continent/VERSION")
STATE_FILE = os.environ.get("CONTINENT_UPDATE_STATE", "/etc/continent/last_update.json")
LOCK_FILE = os.environ.get("CONTINENT_UPDATE_LOCK", "/run/continent-auto-update.lock")
NO_RESTART = os.environ.get("CONTINENT_NO_RESTART", "0") == "1"


def server_host():
    env = os.environ.get("CONTINENT_SERVER_HOST", "").strip()
    if env:
        return env.rstrip("/")
    try:
        with open("/etc/continent/repo.conf", "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line.startswith("SERVER_HOST="):
                    val = line.split("=", 1)[1].strip().strip('"').strip("'")
                    if val:
                        return val.rstrip("/")
    except OSError:
        pass
    return DEFAULT_SERVER


def parse_version(text):
    nums = [int(x) for x in re.findall(r"\d+", str(text or ""))[:4]]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums)


def installed_version():
    for path in (VERSION_FILE, "/etc/version"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                val = f.read().strip()
            if val:
                return val
        except OSError:
            continue
    return "0.0.0"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def remote_meta(timeout=8):
    """Telecharge update.json depuis la source configuree. Retourne (ok, meta, err)."""
    url = os.environ.get("CONTINENT_UPDATE_URL", "").strip()
    if not url:
        base = server_host()
        sep = "&" if "?" in base else "?"
        suffix = "" if base.startswith("file://") else "%sts=%d" % (sep, int(time.time()))
        url = base + "/update.json" + suffix
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "continent-tunnel-update",
                                                   "Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
        meta = json.loads(raw)
    except Exception as exc:
        return False, None, "Source de mise a jour inaccessible: %s" % str(exc)[:120]
    if not isinstance(meta, dict):
        return False, None, "Metadonnees de mise a jour invalides."
    if str(meta.get("channel", "stable")).lower() != "stable":
        return False, None, "Canal de mise a jour non stable refuse."
    if not re.match(r"^\d+(\.\d+){1,3}$", str(meta.get("version", ""))):
        return False, None, "Version distante invalide."
    return True, meta, ""


def status(fetch=True):
    """Retourne l'etat complet des versions (installee/disponible/minimale/obligatoire)."""
    installed = installed_version()
    out = {
        "installed": installed, "available": installed, "minimum_version": installed,
        "mandatory": False, "update_available": False, "update_required": False,
        "channel": "stable", "released": "", "notes": "", "checked_at": _now(),
        "error": "", "source": server_host(),
    }
    if not fetch:
        last = load_last_state()
        if last.get("remote"):
            out.update(last["remote"])
            out["installed"] = installed
            out["update_available"] = parse_version(out["available"]) > parse_version(installed)
            out["update_required"] = bool(
                out.get("mandatory") or parse_version(installed) < parse_version(out.get("minimum_version", "0")))
        return out
    ok, meta, err = remote_meta()
    if not ok:
        out["error"] = err
        return out
    out["available"] = str(meta.get("version", installed))
    out["minimum_version"] = str(meta.get("minimum_version", "0.0.0"))
    out["mandatory"] = bool(meta.get("mandatory", False))
    out["channel"] = str(meta.get("channel", "stable"))
    out["released"] = str(meta.get("released", ""))
    out["notes"] = str(meta.get("notes", ""))
    out["update_available"] = parse_version(out["available"]) > parse_version(installed)
    out["update_required"] = bool(
        out["update_available"] and
        (out["mandatory"] or parse_version(installed) < parse_version(out["minimum_version"])))
    return out


def load_last_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def _save_last_state(data):
    try:
        os.makedirs(os.path.dirname(STATE_FILE) or ".", exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.chmod(STATE_FILE, 0o600)
    except OSError:
        pass


def update_script_path():
    for path in ("/usr/local/sbin/update", "/opt/continent/menu/update.sh"):
        if os.path.exists(path):
            return path
    return ""


def auto_update(log=None, license_check=None):
    """Verifie et applique une mise a jour stable (sans interaction).

    Retourne (ok, message). Ne fait rien si deja a jour ou verrou occupe.
    """
    def _out(msg):
        if log is not None:
            log.append(msg)
        else:
            sys.stderr.write(msg + "\n")

    # Licence : les operations protegees sont suspendues si la licence est invalide.
    if license_check is None:
        try:
            import license_core
            license_check = license_core.guard
        except Exception:
            license_check = None
    if license_check is not None:
        try:
            ok_lic, lic = license_check(force_remote=True)
        except Exception as exc:
            ok_lic, lic = False, {"message": str(exc)}
        if not ok_lic:
            res = {"ok": False, "finished_at": _now(), "message": "Licence invalide",
                   "license": lic.get("status")}
            _save_last_state({"last_run": res})
            return False, "Mise a jour refusee: %s" % (lic.get("message") or "licence invalide.")
    st = status(fetch=True)
    if st.get("error"):
        res = {"ok": False, "finished_at": _now(), "message": st["error"]}
        _save_last_state({"last_run": res, "remote": st})
        return False, st["error"]
    if not st["update_available"]:
        res = {"ok": True, "finished_at": _now(), "message": "Deja a jour (%s)." % st["installed"]}
        _save_last_state({"last_run": res, "remote": st})
        return True, res["message"]
    if NO_RESTART or os.name == "nt":
        _save_last_state({"last_run": {"ok": True, "finished_at": _now(), "message": "simule",
                                       "version": st["available"]}, "remote": st})
        return True, "Mise a jour %s simulee (mode test)." % st["available"]
    script = update_script_path()
    if not script:
        return False, "Script de mise a jour introuvable."
    # Verrou non bloquant : jamais deux mises a jour en parallele.
    lock_fd = None
    try:
        lock_fd = open(LOCK_FILE, "w")
        if os.name != "nt":
            import fcntl
            try:
                fcntl.flock(lock_fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                return False, "Mise a jour deja en cours (verrou occupe)."
        cmd = ["bash", script, "--auto"]
        env = dict(os.environ)
        env["CONTINENT_UPDATE_AUTO"] = "1"
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1200, env=env)
        ok = proc.returncode == 0
        tail = ((proc.stdout or "") + "\n" + (proc.stderr or "")).strip().splitlines()[-8:]
        msg = ("Mise a jour appliquee: %s -> %s." % (st["installed"], installed_version())) if ok \
            else "Mise a jour echouee (rollback effectue)."
        res = {"ok": ok, "finished_at": _now(), "message": msg,
               "from": st["installed"], "to": installed_version(),
               "mandatory": st.get("update_required"), "output_tail": tail}
        _save_last_state({"last_run": res, "remote": st})
        _out(msg)
        return ok, msg
    except Exception as exc:
        res = {"ok": False, "finished_at": _now(), "message": "Echec: %s" % exc}
        _save_last_state({"last_run": res, "remote": st})
        return False, res["message"]
    finally:
        try:
            if lock_fd is not None:
                lock_fd.close()
        except Exception:
            pass


def _cli(argv):
    cmd = argv[0] if argv else "status"
    if cmd == "auto":
        ok, msg = auto_update()
        print(msg)
        return 0 if ok else 1
    if cmd == "status":
        print(json.dumps(status(fetch=True), ensure_ascii=False, indent=2))
        return 0
    if cmd == "installed":
        print(installed_version())
        return 0
    print("Usage: update_core.py auto|status|installed")
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
