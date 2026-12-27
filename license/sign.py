#!/usr/bin/env python3
"""CONTINENT TUNNEL - outil d'administration des licences (a garder cote admin).

La cle privee de signature NE DOIT JAMAIS etre copiee dans ce depot.
Emplacement par defaut (VPS) : /root/.continent_license_private.pem
Surcharge possible : variable CONTINENT_LICENSE_PRIVATE_KEY ou option --private.

Commandes :
  sign                         signe license/licenses.json -> license/licenses.json.sig
  add --key K --ip IP[,IP] --expires AAAA-MM-JJ [--customer NOM] [--note TEXTE]
  renew --key K --expires AAAA-MM-JJ
  ips --key K --ip IP[,IP]
  suspend --key K | revoke --key K | activate --key K
  list
  new-key [--count N]          genere N cles au format XXXXX-XXXXX-XXXXX-XXXXX-XXXXX
  keygen --private CHEMIN --public CHEMIN   cree une nouvelle paire Ed25519
  verify                       verifie la signature avec module/license_core.py

Toute modification de licenses.json est suivie d'une signature automatique.
"""
import argparse
import base64
import json
import os
import re
import secrets
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LICENSE_JSON = os.path.join(HERE, "licenses.json")
LICENSE_SIG = os.path.join(HERE, "licenses.json.sig")
KEY_RE = re.compile(r"^[A-Z0-9]{5}(-[A-Z0-9]{5}){4}$")
ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
IP_RE = re.compile(r"^(?:(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)\.){3}"
                   r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)$")


def default_key_path():
    return os.environ.get("CONTINENT_LICENSE_PRIVATE_KEY", "/root/.continent_license_private.pem")


def new_key():
    return "-".join("".join(secrets.choice(ALPHA) for _ in range(5)) for _ in range(5))


def load_doc():
    with open(LICENSE_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


def save_doc(doc):
    with open(LICENSE_JSON, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")


def sign(private_key=None):
    key = private_key or default_key_path()
    if not os.path.isfile(key):
        print("Cle privee introuvable: %s" % key)
        return 1
    with open(LICENSE_JSON, "rb") as f:
        payload = f.read()
    res = subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", key, "-rawin",
                          "-in", LICENSE_JSON, "-out", LICENSE_SIG + ".bin"],
                         capture_output=True, text=True)
    if res.returncode != 0:
        res = subprocess.run(["openssl", "pkeyutl", "-sign", "-inkey", key,
                              "-in", LICENSE_JSON, "-out", LICENSE_SIG + ".bin"],
                             capture_output=True, text=True)
    if res.returncode != 0:
        print("Signature impossible: %s" % (res.stderr or res.stdout))
        return 1
    with open(LICENSE_SIG + ".bin", "rb") as f:
        sig = f.read()
    if len(sig) != 64:
        print("Signature de taille inattendue (%d octets)." % len(sig))
        return 1
    with open(LICENSE_SIG, "w", encoding="ascii") as f:
        f.write(base64.b64encode(sig).decode("ascii") + "\n")
    os.remove(LICENSE_SIG + ".bin")
    print("OK: licenses.json signe (%d octets de charge utile)." % len(payload))
    return 0


def verify():
    sys.path.insert(0, os.path.join(ROOT, "module"))
    import license_core
    with open(LICENSE_JSON, "rb") as f:
        payload = f.read()
    with open(LICENSE_SIG, "r", encoding="ascii") as f:
        sig = f.read().strip()
    ok, doc, err = license_core.verify_signed(payload, sig)
    if ok:
        print("OK: signature valide (%d licence(s))." % len(doc.get("licenses", [])))
        return 0
    print("ECHEC: %s" % err)
    return 1


def parse_ips(text):
    ips = [x.strip() for x in str(text).replace(";", ",").split(",") if x.strip()]
    for ip in ips:
        if not IP_RE.match(ip):
            raise SystemExit("IP invalide: %s" % ip)
    return ips


def check_date(text):
    if not DATE_RE.match(text):
        raise SystemExit("Date invalide (AAAA-MM-JJ): %s" % text)
    return text


def find(doc, key):
    key = key.strip().upper()
    for entry in doc["licenses"]:
        if entry.get("key") == key:
            return entry
    raise SystemExit("Cle inconnue: %s" % key)


def cmd_add(args):
    doc = load_doc()
    key = args.key.strip().upper()
    if not KEY_RE.match(key):
        raise SystemExit("Format de cle invalide (XXXXX-XXXXX-XXXXX-XXXXX-XXXXX).")
    if any(e.get("key") == key for e in doc["licenses"]):
        raise SystemExit("Cette cle existe deja.")
    doc["licenses"].append({
        "key": key, "customer": args.customer or "", "ips": parse_ips(args.ip),
        "expires": check_date(args.expires), "status": "active", "note": args.note or "",
    })
    doc["updated"] = __import__("datetime").date.today().strftime("%Y-%m-%d")
    save_doc(doc)
    return sign(args.private)


def cmd_update(args, field):
    doc = load_doc()
    entry = find(doc, args.key)
    if field == "ips":
        entry["ips"] = parse_ips(args.ip)
    elif field == "expires":
        entry["expires"] = check_date(args.expires)
    elif field == "status":
        entry["status"] = args.status
    doc["updated"] = __import__("datetime").date.today().strftime("%Y-%m-%d")
    save_doc(doc)
    return sign(args.private)


def cmd_keygen(args):
    priv = args.private or default_key_path()
    pub = args.public or (priv + ".pub")
    if os.path.exists(priv) and not args.force:
        raise SystemExit("La cle privee existe deja: %s (utilisez --force pour la remplacer)." % priv)
    r = subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out", priv],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("Echec generation: %s" % (r.stderr or r.stdout))
    os.chmod(priv, 0o600)
    subprocess.run(["openssl", "pkey", "-in", priv, "-pubout", "-out", pub], check=True,
                   capture_output=True, text=True)
    with open(pub, "r", encoding="ascii") as f:
        pem = f.read()
    der = base64.b64decode("".join(l for l in pem.splitlines() if not l.startswith("-----")))
    raw = der[-32:]
    print("Cle privee : %s (600)" % priv)
    print("Cle publique (fichier) : %s" % pub)
    print("PUBLIC_KEY_B64=%s   # a reporter dans module/license_core.py" % base64.b64encode(raw).decode())
    return 0


def main():
    parser = argparse.ArgumentParser(description="Administration des licences CONTINENT TUNNEL")
    parser.add_argument("--private", default=None)
    sub = parser.add_subparsers(dest="cmd")

    p = sub.add_parser("sign")
    p.add_argument("--private", default=argparse.SUPPRESS)

    p = sub.add_parser("verify")

    p = sub.add_parser("add")
    p.add_argument("--key", required=True)
    p.add_argument("--ip", required=True)
    p.add_argument("--expires", required=True)
    p.add_argument("--customer", default="")
    p.add_argument("--note", default="")
    p.add_argument("--private", default=argparse.SUPPRESS)

    p = sub.add_parser("renew")
    p.add_argument("--key", required=True)
    p.add_argument("--expires", required=True)
    p.add_argument("--private", default=argparse.SUPPRESS)

    p = sub.add_parser("ips")
    p.add_argument("--key", required=True)
    p.add_argument("--ip", required=True)
    p.add_argument("--private", default=argparse.SUPPRESS)

    for name in ("suspend", "revoke", "activate"):
        p = sub.add_parser(name)
        p.add_argument("--key", required=True)
        p.add_argument("--private", default=argparse.SUPPRESS)

    sub.add_parser("list")
    p = sub.add_parser("new-key")
    p.add_argument("--count", type=int, default=1)
    p = sub.add_parser("keygen")
    p.add_argument("--private", default=None)
    p.add_argument("--public", default=None)
    p.add_argument("--force", action="store_true")
    args = parser.parse_args()

    if args.cmd == "sign":
        return sign(args.private)
    if args.cmd == "verify":
        return verify()
    if args.cmd == "add":
        return cmd_add(args)
    if args.cmd == "renew":
        return cmd_update(args, "expires")
    if args.cmd == "ips":
        return cmd_update(args, "ips")
    if args.cmd in ("suspend", "revoke", "activate"):
        args.status = {"suspend": "suspended", "revoke": "revoked", "activate": "active"}[args.cmd]
        return cmd_update(args, "status")
    if args.cmd == "list":
        doc = load_doc()
        for e in doc["licenses"]:
            print("%s | %s | %s | %s | %s" % (e.get("key"), e.get("status"),
                                              e.get("expires"), ",".join(e.get("ips") or []),
                                              e.get("customer", "")))
        return 0
    if args.cmd == "new-key":
        for _ in range(args.count):
            print(new_key())
        return 0
    if args.cmd == "keygen":
        return cmd_keygen(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
