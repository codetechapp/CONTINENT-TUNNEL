#!/usr/bin/env python3
"""CONTINENT TUNNEL - licence centralisee signee (Ed25519, stdlib uniquement).

Fonctionnement :
- la source centrale est un fichier JSON public du depot GitHub
  (license/licenses.json) accompagne de sa signature (license/licenses.json.sig) ;
- la cle publique de verification est integree ici ; la cle privee de signature
  reste HORS du depot ;
- chaque licence associe une cle unique, une ou plusieurs IP autorisees et une
  date d'expiration ;
- le dernier etat signe valide est mis en cache localement (fichier 600) pour
  supporter une indisponibilite temporaire de GitHub ;
- a expiration, les fonctionnalites protegees sont suspendues ; apres 7 jours
  d'expiration confirmes en ligne (et seulement dans ce cas), la desinstallation
  du projet peut etre declenchee apres sauvegarde.

Ce module n'importe pas store : il peut etre execute seul par l'installateur
avant l'installation du backend.
"""
import base64
import hashlib
import json
import os
import stat
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta

PUBLIC_KEY_B64 = "A7pa9sj7HQbP/VfDdkhrae+bJHDkKgOZ7g8MabVdMIo="
PUBLIC_KEY = base64.b64decode(PUBLIC_KEY_B64)

DEFAULT_BASE_URL = "https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/license"
DATA_DIR = os.environ.get("CONTINENT_DATA_DIR", "/etc/continent")
LICENSE_FILE = os.environ.get("CONTINENT_LICENSE_FILE", os.path.join(DATA_DIR, "license.json"))
KEY_FILE = os.environ.get("CONTINENT_LICENSE_KEY_FILE", os.path.join(DATA_DIR, "license.key"))
IP_FILE = os.path.join(DATA_DIR, "public_ip")
REMOTE_TTL = int(os.environ.get("CONTINENT_LICENSE_TTL", "3600"))
AUTO_UNINSTALL_DAYS = 7
KEY_RE = __import__("re").compile(r"^[A-Z0-9]{5}(-[A-Z0-9]{5}){4}$")
_IP_RE = __import__("re").compile(
    r"^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$")

# ---------------------------------------------------------------------------
# Ed25519 (RFC 8032) - verification pure Python
# ---------------------------------------------------------------------------
_P = 2 ** 255 - 19
_L = 2 ** 252 + 27742317777372353535851937790883648493
_D = (-121665 * pow(121666, _P - 2, _P)) % _P
_I = pow(2, (_P - 1) // 4, _P)


def _xrecover(y):
    xx = (y * y - 1) * pow((_D * y * y + 1) % _P, _P - 2, _P) % _P
    x = pow(xx, (_P + 3) // 8, _P)
    if (x * x - xx) % _P != 0:
        x = (x * _I) % _P
    if x % 2 != 0:
        x = _P - x
    return x


_BY = 4 * pow(5, _P - 2, _P) % _P
_B = (_xrecover(_BY), _BY)


def _edwards(pt, qt):
    x1, y1 = pt
    x2, y2 = qt
    den = (_D * x1 * x2 * y1 * y2) % _P
    x3 = (x1 * y2 + x2 * y1) * pow((1 + den) % _P, _P - 2, _P) % _P
    y3 = (y1 * y2 + x1 * x2) * pow((1 - den) % _P, _P - 2, _P) % _P
    return (x3, y3)


def _scalarmult(pt, e):
    if e == 0:
        return (0, 1)
    q = _scalarmult(pt, e // 2)
    q = _edwards(q, q)
    if e & 1:
        q = _edwards(q, pt)
    return q


def _decodepoint(raw):
    if len(raw) != 32:
        raise ValueError("point length")
    y = int.from_bytes(raw, "little") & ((1 << 255) - 1)
    if y >= _P:
        raise ValueError("point range")
    x = _xrecover(y)
    if (x & 1) != (raw[31] >> 7):
        x = _P - x
    pt = (x, y)
    if (-x * x + y * y - 1 - _D * x * x * y * y) % _P != 0:
        raise ValueError("point off curve")
    return pt


def ed25519_verify(pubkey, message, signature):
    try:
        if len(pubkey) != 32 or len(signature) != 64:
            return False
        r_pt = _decodepoint(signature[:32])
        a_pt = _decodepoint(pubkey)
        s = int.from_bytes(signature[32:], "little")
        if s >= _L:
            return False
        h = int.from_bytes(hashlib.sha512(signature[:32] + pubkey + message).digest(),
                           "little") % _L
        return _scalarmult(_B, s) == _edwards(r_pt, _scalarmult(a_pt, h))
    except Exception:
        return False


def verify_signed(payload, sig_b64, pubkey=None):
    """Verifie une charge utile et sa signature base64. Retourne (ok, doc, err)."""
    try:
        sig = base64.b64decode(str(sig_b64 or "").strip())
    except Exception:
        return False, None, "Signature illisible."
    if not ed25519_verify(pubkey or PUBLIC_KEY, payload, sig):
        return False, None, "Signature invalide."
    try:
        doc = json.loads(payload.decode("utf-8"))
    except Exception:
        return False, None, "Source de licence illisible."
    if not isinstance(doc, dict) or not isinstance(doc.get("licenses"), list):
        return False, None, "Format de licence invalide."
    return True, doc, ""


# ---------------------------------------------------------------------------
# Utilitaires cle / dates / fichiers
# ---------------------------------------------------------------------------

def normalize_key(key):
    text = str(key or "").strip().upper()
    for ch in ("\u2013", "\u2014", "\u2212", "_", " "):
        text = text.replace(ch, "-")
    while "--" in text:
        text = text.replace("--", "-")
    return text


def valid_key_format(key):
    return bool(KEY_RE.match(normalize_key(key)))


def format_key_display(key):
    key = normalize_key(key)
    if len(key) >= 5 and valid_key_format(key):
        return key[:5] + "-*****-*****-*****-" + key[-5:]
    return key


def mask_key(key):
    key = normalize_key(key)
    if len(key) < 10:
        return key
    return key[:5] + "-*****-*****-*****-" + key[-5:]


def _today():
    override = os.environ.get("CONTINENT_LICENSE_TODAY", "").strip()
    if override:
        try:
            return datetime.strptime(override[:10], "%Y-%m-%d").date()
        except ValueError:
            pass
    return datetime.now().date()


def _now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _parse_day(value):
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except Exception:
        return None


def _valid_ip(ip):
    ip = str(ip or "").strip()
    if _IP_RE.match(ip):
        return True
    return ":" in ip and all(c in "0123456789abcdefABCDEF:." for c in ip)


def _read_key_file():
    for path in (KEY_FILE, os.path.join(DATA_DIR, "license.key")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                key = normalize_key(f.read())
            if key:
                return key
        except OSError:
            pass
    return ""


def _atomic_write(path, text, mode=0o600):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
    finally:
        try:
            os.chmod(tmp, mode)
        except OSError:
            pass
    os.replace(tmp, path)
    try:
        os.chmod(path, mode)
    except OSError:
        pass


def save_key(key):
    key = normalize_key(key)
    if not key:
        return False
    try:
        _atomic_write(KEY_FILE, key + "\n", 0o600)
        return True
    except OSError:
        return False


def load_state():
    try:
        with open(LICENSE_FILE, "r", encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except Exception:
        return {}


def save_state(state):
    try:
        _atomic_write(LICENSE_FILE, json.dumps(state, ensure_ascii=False, indent=2) + "\n", 0o600)
        return True
    except OSError:
        return False


def _append_history(state, item):
    hist = state.get("history")
    if not isinstance(hist, list):
        hist = []
    hist.append(item)
    state["history"] = hist[-50:]


# ---------------------------------------------------------------------------
# IP publique
# ---------------------------------------------------------------------------

def get_public_ip(force=False, timeout=4):
    override = (os.environ.get("CONTINENT_PUBLIC_IP") or "").strip()
    if override and _valid_ip(override):
        try:
            _atomic_write(IP_FILE, override + "\n", 0o644)
        except OSError:
            pass
        return override
    cached = ""
    try:
        with open(IP_FILE, "r", encoding="utf-8") as f:
            cached = f.read().strip()
        if not force and cached and _valid_ip(cached) and (time.time() - os.path.getmtime(IP_FILE)) < 3600:
            return cached
    except OSError:
        pass
    urls = ("https://api.ipify.org", "https://ipv4.icanhazip.com")
    for url in urls:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "continent-tunnel-license"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                ip = resp.read().decode("ascii", "ignore").strip()
            if _valid_ip(ip):
                try:
                    _atomic_write(IP_FILE, ip + "\n", 0o644)
                except OSError:
                    pass
                return ip
        except Exception:
            continue
    return cached if _valid_ip(cached) else ""


# ---------------------------------------------------------------------------
# Source centrale
# ---------------------------------------------------------------------------

def central_base_url():
    base = os.environ.get("CONTINENT_LICENSE_BASE_URL", "").strip()
    if base:
        return base.rstrip("/")
    return DEFAULT_BASE_URL


def _read_url(url, timeout=6):
    req = urllib.request.Request(url, headers={"User-Agent": "continent-tunnel-license",
                                               "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_central(timeout=6):
    """Telecharge licenses.json + .sig et verifie la signature. Retourne (ok, payload, sig, doc, err)."""
    base = central_base_url()
    sep = "&" if "?" in base else "?"
    suffix = "" if base.startswith("file://") else "%sts=%d" % (sep, int(time.time()))
    try:
        payload = _read_url(base + "/licenses.json" + suffix, timeout=timeout)
        sig = _read_url(base + "/licenses.json.sig" + suffix, timeout=timeout).decode("ascii", "ignore").strip()
    except Exception as exc:
        return False, b"", "", None, "Source de licence inaccessible: %s" % str(exc)[:120]
    ok, doc, err = verify_signed(payload, sig)
    if not ok:
        return False, b"", "", None, err
    return True, payload, sig, doc, ""


def _find_entry(doc, key):
    if not isinstance(doc, dict):
        return None
    for entry in doc.get("licenses") or []:
        if isinstance(entry, dict) and normalize_key(entry.get("key", "")) == key:
            return entry
    return None


def _evaluate(payload, sig, doc, key, ip, source, remote_ok, remote_error, state):
    """Calcule le resultat de licence a partir d'une charge utile signee verifiee."""
    today = _today()
    result = {
        "valid": False, "status": "unverified", "key": mask_key(key), "key_format_ok": valid_key_format(key),
        "expires": None, "days_left": None, "ips": [], "ip": ip, "source": source,
        "remote_ok": bool(remote_ok), "remote_error": remote_error or "",
        "last_check_at": _now_str(), "expired_since": state.get("expired_since"),
        "uninstall_due": False, "customer": "", "entry_status": "", "message": "",
        "central_updated": (doc or {}).get("updated", "") if isinstance(doc, dict) else "",
        "auto_uninstall_done": bool(state.get("auto_uninstall_done")),
    }
    if not valid_key_format(key):
        result["status"] = "invalid_format"
        result["message"] = "Format de cle invalide (XXXXX-XXXXX-XXXXX-XXXXX-XXXXX)."
        return result
    if not doc:
        result["status"] = "unverified"
        result["message"] = ("Impossible de verifier la licence (source centrale indisponible "
                             "et aucune donnee signee en cache).")
        return result
    entry = _find_entry(doc, key)
    if not entry:
        result["status"] = "unknown_key"
        result["message"] = "Cle de licence inconnue."
        state.pop("expired_since", None)
        result["expired_since"] = None
        return result
    entry_status = str(entry.get("status", "active") or "active").lower()
    result["entry_status"] = entry_status
    result["customer"] = str(entry.get("customer", "") or "")
    ips = [str(x).strip() for x in (entry.get("ips") or []) if str(x).strip()]
    result["ips"] = ips
    expires = _parse_day(entry.get("expires"))
    result["expires"] = expires.strftime("%Y-%m-%d") if expires else None
    if expires:
        result["days_left"] = (expires - today).days
    if entry_status != "active":
        result["status"] = "suspended"
        result["message"] = "Licence suspendue ou revoquee (%s)." % entry_status
        state.pop("expired_since", None)
        result["expired_since"] = None
        return result
    if not expires:
        result["status"] = "unverified"
        result["message"] = "Licence sans date d'expiration valide."
        return result
    if expires < today:
        result["status"] = "expired"
        result["message"] = "Licence expiree depuis le %s." % result["expires"]
        if remote_ok:
            if not state.get("expired_since"):
                state["expired_since"] = today.strftime("%Y-%m-%d")
            result["expired_since"] = state.get("expired_since")
            since = _parse_day(state.get("expired_since"))
            if since and (today - since).days >= AUTO_UNINSTALL_DAYS:
                result["uninstall_due"] = True
        return result
    if not ips or not ip or ip not in ips:
        result["status"] = "ip_denied"
        result["message"] = "IP %s non autorisee pour cette licence." % (ip or "inconnue")
        state.pop("expired_since", None)
        result["expired_since"] = None
        return result
    result["valid"] = True
    result["status"] = "valid"
    result["message"] = "Licence valide jusqu'au %s." % result["expires"]
    state.pop("expired_since", None)
    result["expired_since"] = None
    return result


def check(key=None, ip=None, force_remote=False, timeout=6, save=True):
    """Verifie la licence. Retourne le resultat detaille (dict).

    - telecharge la source centrale si necessaire (TTL ou force_remote) ;
    - en cas d'echec reseau, utilise le cache signe (jamais de desinstallation) ;
    - met a jour l'etat local et l'historique des validations.
    """
    state = load_state()
    key = normalize_key(key or os.environ.get("CONTINENT_LICENSE_KEY", "") or _read_key_file()
                        or state.get("key", ""))
    if key != state.get("key"):
        state = {"key": key, "history": state.get("history", [])[-10:]}
    ip = ip or get_public_ip()
    now_ts = time.time()
    last_remote = 0
    try:
        last_remote = float(state.get("last_remote_ok_ts") or 0)
    except Exception:
        last_remote = 0
    need_remote = force_remote or not state.get("payload") or (now_ts - last_remote) > REMOTE_TTL
    remote_ok = False
    remote_err = ""
    payload = state.get("payload", "")
    sig = state.get("signature", "")
    doc = None
    if isinstance(payload, str) and payload and sig:
        ok_c, doc_c, _err = verify_signed(payload.encode("utf-8"), sig)
        if ok_c:
            doc = doc_c
        else:
            doc = None
            payload, sig = "", ""
    if need_remote:
        if os.environ.get("CONTINENT_LICENSE_OFFLINE") == "1":
            remote_err = "Verification distante desactivee (mode hors ligne)."
        else:
            ok_f, new_payload, new_sig, new_doc, err = fetch_central(timeout=timeout)
            if ok_f:
                remote_ok = True
                payload = new_payload.decode("utf-8")
                sig = new_sig
                doc = new_doc
                state["last_remote_ok_ts"] = now_ts
                state["last_remote_ok_at"] = _now_str()
            else:
                remote_err = err
    result = _evaluate(payload, sig, doc, key, ip, "remote" if remote_ok else ("cache" if doc else "none"),
                       remote_ok, remote_err, state)
    state["key"] = key
    state["public_ip"] = ip
    if payload and sig:
        state["payload"] = payload
        state["signature"] = sig
    state["last_check_at"] = result["last_check_at"]
    state["last_check_ok"] = bool(remote_ok)
    state["last_remote_error"] = remote_err
    state["status"] = result["status"]
    state["expires"] = result["expires"]
    state["expired_since"] = result.get("expired_since")
    _append_history(state, {"ts": result["last_check_at"], "status": result["status"],
                            "ip": ip, "expires": result["expires"],
                            "source": result["source"], "valid": result["valid"]})
    if save:
        save_state(state)
        if result["valid"]:
            save_key(key)
    return result


def cached_status(max_age=None):
    """Retourne l'etat courant sans forcer le reseau, sauf cache absent/expire."""
    state = load_state()
    key = normalize_key(os.environ.get("CONTINENT_LICENSE_KEY", "") or _read_key_file()
                        or state.get("key", ""))
    ip = get_public_ip()
    try:
        last_remote = float(state.get("last_remote_ok_ts") or 0)
    except Exception:
        last_remote = 0
    fresh = bool(state.get("payload")) and (time.time() - last_remote) <= REMOTE_TTL
    if max_age is not None:
        fresh = bool(state.get("payload")) and (time.time() - last_remote) <= int(max_age)
    if fresh:
        payload = state.get("payload", "")
        sig = state.get("signature", "")
        ok_c, doc, _err = verify_signed(payload.encode("utf-8"), sig) if payload else (False, None, "")
        if ok_c:
            result = _evaluate(payload, sig, doc, key, ip, "cache", False, "",
                               dict(state, expired_since=state.get("expired_since")))
            result["expired_since"] = state.get("expired_since")
            return result
    return check(force_remote=(not state.get("payload")))


def guard(force_remote=False):
    """Garde-fou pour panel / terminal / bot : (ok, resultat)."""
    if force_remote:
        res = check(force_remote=True)
        return bool(res.get("valid")), res
    res = cached_status()
    return bool(res.get("valid")), res


def maybe_auto_uninstall(result, dry_run=False):
    """Desinstallation apres 7 jours d'expiration confirmee EN LIGNE.

    Securites : source centrale accessible (remote_ok), licence toujours expiree,
    aucune prolongation, sauvegarde creee avant toute suppression.
    """
    if not result or not result.get("uninstall_due") or not result.get("remote_ok"):
        return False, "Desinstallation automatique non requise."
    if os.environ.get("CONTINENT_NO_RESTART") == "1" or os.name == "nt":
        return False, "Desinstallation automatique simulee (mode test)."
    if os.environ.get("CONTINENT_LICENSE_OFFLINE") == "1":
        return False, "Source centrale indisponible : desinstallation annulee."
    state = load_state()
    if state.get("auto_uninstall_done"):
        return False, "Desinstallation automatique deja effectuee."
    if dry_run:
        return True, "Desinstallation automatique due (simulation)."
    uninstall = "/usr/local/sbin/uninstall"
    if not os.path.exists(uninstall):
        uninstall = "/opt/continent/menu/uninstall.sh"
    if not os.path.exists(uninstall):
        return False, "Script de desinstallation introuvable."
    # Derniere verification en ligne juste avant d'agir.
    recheck = check(force_remote=True)
    if recheck.get("valid") or not recheck.get("uninstall_due"):
        return False, "Licence prolongee ou non confirmee : desinstallation annulee."
    state = load_state()
    state["auto_uninstall_started_at"] = _now_str()
    state["auto_uninstall_done"] = True
    save_state(state)
    try:
        import subprocess
        backup_cli = "/opt/continent/continent_cli.py"
        if os.path.exists(backup_cli):
            subprocess.run(["/usr/bin/python3", backup_cli, "backup", "create",
                            "--note", "avant desinstallation licence expiree"],
                           capture_output=True, text=True, timeout=300)
        subprocess.run(["bash", uninstall, "--force"], capture_output=True, text=True, timeout=300)
        return True, "Desinstallation automatique effectuee apres sauvegarde."
    except Exception as exc:
        return False, "Echec de la desinstallation automatique: %s" % exc


def status_summary(result):
    lines = [
        "Statut : %s" % result.get("status", "?"),
        "Cle : %s" % result.get("key", "-"),
        "Expiration : %s%s" % (result.get("expires") or "-",
                               (" (%+d j)" % result["days_left"]) if result.get("days_left") is not None else ""),
        "IP serveur : %s" % (result.get("ip") or "inconnue"),
        "IP autorisees : %s" % (", ".join(result.get("ips") or []) or "-"),
        "Source : %s" % result.get("source", "-"),
        "Derniere verification : %s" % result.get("last_check_at", "-"),
    ]
    if result.get("expired_since") and result.get("status") == "expired":
        lines.append("Expiration constatee en ligne depuis : %s" % result["expired_since"])
    if result.get("message"):
        lines.append("Message : %s" % result["message"])
    return lines


# ---------------------------------------------------------------------------
# CLI autonome (utilisee par l'installateur et les taches planifiees)
# ---------------------------------------------------------------------------

def _cli(argv):
    action = argv[0] if argv else "status"
    key = None
    if "--key" in argv:
        i = argv.index("--key")
        if i + 1 < len(argv):
            key = argv[i + 1]
    force = "--force" in argv
    if action in ("check", "validate", "activate"):
        res = check(key=key, force_remote=True)
        if action == "activate" and res.get("valid"):
            save_key(res.get("key") if not key else key)
        if "--json" in argv:
            print(json.dumps(res, ensure_ascii=False))
        else:
            for line in status_summary(res):
                print(line)
        return 0 if res.get("valid") else 1
    if action == "status":
        res = cached_status()
        if "--json" in argv:
            print(json.dumps(res, ensure_ascii=False))
        else:
            for line in status_summary(res):
                print(line)
        return 0 if res.get("valid") else 1
    if action == "guard":
        ok, res = guard(force_remote=force)
        if "--json" in argv:
            print(json.dumps(res, ensure_ascii=False))
        else:
            print(res.get("message", ""))
            print(json.dumps(res, ensure_ascii=False))
        return 0 if ok else 1
    if action == "auto-uninstall":
        res = check(force_remote=True)
        ok, msg = maybe_auto_uninstall(res, dry_run="--dry-run" in argv)
        print(msg)
        # Service systemd : code 0 si aucune action n'est requise (licence valide,
        # pas encore due, source indisponible, simulation), 1 seulement en cas d'echec reel.
        if ok or res.get("valid") or not res.get("uninstall_due"):
            return 0
        low = msg.lower()
        if "non requise" in low or "deja" in low or "annulee" in low or "simulee" in low:
            return 0
        return 1
    print("Usage: license_core.py check|validate|activate|status|guard|auto-uninstall "
          "[--key CLE] [--force] [--json] [--dry-run]")
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv[1:]))
