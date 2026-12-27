"""CONTINENT TUNNEL - certificats TLS (Let's Encrypt via acme.sh).

Le domaine est lu depuis la base (settings.domain), avec repli sur
/etc/xray/domain et /root/domain. Les operations reelles ne s'executent
que sur un VPS Linux (pas en mode test).
"""
import os
import re
import subprocess
import sys
import time

import store

ACME_HOME = "/root/.acme.sh"
ACME_SH = os.path.join(ACME_HOME, "acme.sh")
ACME_DEFAULT_CA = "https://acme-v02.api.letsencrypt.org/directory"
ACME_REPO_RAW = "https://raw.githubusercontent.com/acmesh-official/acme.sh/master/acme.sh"
SSL_RENEW = "/usr/local/bin/ssl_renew.sh"


def _run(cmd, timeout=180):
    try:
        return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True,
                              text=True, timeout=timeout)
    except Exception as exc:
        return subprocess.CompletedProcess(cmd, 1, "", str(exc))


def current_domain():
    dom = (store.get_setting("domain", "") or "").strip().lower()
    if dom:
        return dom
    for path in ("/etc/xray/domain", "/root/domain"):
        try:
            with open(path, "r", encoding="utf-8") as f:
                dom = f.read().strip().lower()
            if dom:
                return dom
        except OSError:
            pass
    return ""


def cert_paths():
    return store.NGINX_CERT, store.NGINX_KEY


def _snippet(text, limit=800):
    text = (text or "").strip()
    lines = [l for l in text.splitlines() if l.strip()]
    return " | ".join(lines[-6:])[:limit]


def cert_info(cert=None, key=None):
    """Retourne un dict d'informations sur le certificat courant."""
    cert = cert or store.NGINX_CERT
    key = key or store.NGINX_KEY
    info = {"domain": current_domain(), "cert": cert, "key": key, "exists": False,
            "key_exists": os.path.exists(key), "valid": False, "subject": "",
            "issuer": "", "not_before": "", "not_after": "", "days_left": None,
            "matches_domain": False, "error": ""}
    if not os.path.exists(cert):
        info["error"] = "Certificat absent: %s" % cert
        return info
    info["exists"] = True
    res = _run(["openssl", "x509", "-in", cert, "-noout", "-subject", "-issuer",
                "-dates", "-checkend", "0"], timeout=15)
    out = (res.stdout or "") + "\n" + (res.stderr or "")
    for line in out.splitlines():
        line = line.strip()
        if line.startswith("subject="):
            info["subject"] = line.split("=", 1)[1].strip()
        elif line.startswith("issuer="):
            info["issuer"] = line.split("=", 1)[1].strip()
        elif line.startswith("notBefore="):
            info["not_before"] = line.split("=", 1)[1].strip()
        elif line.startswith("notAfter="):
            info["not_after"] = line.split("=", 1)[1].strip()
    info["valid"] = res.returncode == 0 and "Certificate will not expire" in out
    m = re.search(r"CN\s*=\s*([A-Za-z0-9.*_-]+)", info["subject"])
    cn = m.group(1).lower() if m else ""
    dom = info["domain"].lower()
    if cn and dom:
        info["matches_domain"] = (cn == dom or (cn.startswith("*.") and dom.endswith(cn[1:])))
    if info["not_after"]:
        try:
            end = time.mktime(time.strptime(info["not_after"], "%b %d %H:%M:%S %Y %Z"))
            info["days_left"] = int((end - time.time()) // 86400)
        except Exception:
            pass
    if not info["valid"] and not info["error"]:
        info["error"] = "Certificat expire ou invalide."
    return info


def _ensure_acme(server_host=None):
    os.makedirs(ACME_HOME, exist_ok=True)
    try:
        os.chmod(ACME_HOME, 0o700)
    except OSError:
        pass
    if not (os.path.isfile(ACME_SH) and os.access(ACME_SH, os.X_OK)):
        urls = []
        if server_host:
            urls.append(server_host.rstrip("/") + "/module/external/acme/acme.sh")
        urls.append(ACME_REPO_RAW)
        for url in urls:
            r = _run(["curl", "-fsSL", "--max-time", "30", "-o", ACME_SH, url], timeout=45)
            if r.returncode == 0 and os.path.getsize(ACME_SH) > 10000:
                break
        if not (os.path.isfile(ACME_SH) and os.path.getsize(ACME_SH) > 10000):
            return False, "Telechargement acme.sh impossible."
        os.chmod(ACME_SH, 0o700)
    # Toujours definir l'autorite de certification (sans changer de compte).
    res = _run([ACME_SH, "--set-default-ca", "--server", "letsencrypt", "--home", ACME_HOME],
               timeout=30)
    _ = res
    return True, ""


def _install_cert(domain):
    hi = _run(["openssl", "ecparam", "-name", "prime256v1", "-genkey", "-noout"], timeout=10)
    # acme.sh 3.1.9+ refuse -k ec-256 sans --force : on utilise sa cle par defaut (ec-384).
    res = _run([ACME_SH, "--install-cert", "-d", domain, "--ecc",
                "--fullchainpath", store.NGINX_CERT, "--keypath", store.NGINX_KEY,
                "--reloadcmd", "systemctl reload nginx >/dev/null 2>&1 || true",
                "--home", ACME_HOME], timeout=60)
    if res.returncode != 0:
        # Certaines versions utilisent --installcert (sans tiret) et --fullchain-file.
        res = _run([ACME_SH, "--installcert", "-d", domain,
                    "--fullchainpath", store.NGINX_CERT, "--keypath", store.NGINX_KEY,
                    "--reloadcmd", "systemctl reload nginx >/dev/null 2>&1 || true",
                    "--home", ACME_HOME], timeout=60)
    if res.returncode != 0 or not os.path.exists(store.NGINX_CERT):
        return False, "Installation du certificat echouee: %s" % _snippet(res.stderr or res.stdout)
    try:
        os.chmod(store.NGINX_KEY, 0o600)
        os.chmod(store.NGINX_CERT, 0o644)
    except OSError:
        pass
    _ = hi
    return True, ""


def _kill_nginx_noise():
    pass


def issue_cert(domain=None, server_host=None, stop_nginx=True, timeout=240):
    """Emmet un certificat (ou reinstalle celui d'acme.sh) pour le domaine."""
    domain = (domain or current_domain() or "").strip().lower()
    if not domain:
        return False, "Aucun domaine configure."
    if store.NO_RESTART or os.name == "nt":
        return False, "Emission de certificat indisponible hors VPS."
    ok, msg = _ensure_acme(server_host)
    if not ok:
        return False, msg
    nginx_was_active = False
    if stop_nginx:
        act = _run(["systemctl", "is-active", "nginx"], timeout=10)
        nginx_was_active = act.returncode == 0
        if nginx_was_active:
            _run(["systemctl", "stop", "nginx"], timeout=30)
            time.sleep(1)
    try:
        # 1) Si un certificat acme.sh existe deja pour ce domaine, on le reutilise.
        res = _run([ACME_SH, "--install-cert", "-d", domain, "--ecc",
                    "--fullchainpath", store.NGINX_CERT, "--keypath", store.NGINX_KEY,
                    "--reloadcmd", "systemctl reload nginx >/dev/null 2>&1 || true",
                    "--home", ACME_HOME], timeout=60)
        if res.returncode == 0 and os.path.exists(store.NGINX_CERT):
            ok_i, msg_i = True, ""
        else:
            res = _run([ACME_SH, "--issue", "-d", domain, "--standalone",
                        "--home", ACME_HOME], timeout=timeout)
            if res.returncode != 0:
                return False, "Emission Let's Encrypt echouee: %s" % _snippet(res.stderr or res.stdout)
            ok_i, msg_i = _install_cert(domain)
        if not ok_i:
            return False, msg_i
    finally:
        if stop_nginx:
            st = _run(["systemctl", "start", "nginx"], timeout=20)
            _ = st
            if nginx_was_active:
                _run(["systemctl", "is-active", "nginx"], timeout=10)
    _install_renew_cron()
    info = cert_info()
    if not info["exists"] or not info["valid"]:
        return False, "Certificat installe mais invalide: %s" % (info.get("error") or "verifiez openssl")
    return True, "Certificat valide pour %s (expire le %s)." % (domain, info["not_after"])


def _install_renew_cron():
    """Installe ssl_renew.sh et l'entree cron du projet (sans doublon)."""
    src = None
    for cand in (os.path.join(os.path.dirname(os.path.abspath(__file__)), "ssl_renew.sh"),
                 "/opt/continent/lib/ssl_renew.sh"):
        if os.path.isfile(cand):
            src = cand
            break
    if src:
        try:
            with open(src, "r", encoding="utf-8") as f:
                content = f.read()
            with open(SSL_RENEW, "w", encoding="utf-8") as f:
                f.write(content)
            os.chmod(SSL_RENEW, 0o755)
        except OSError:
            pass
    # Entree cron systeme dediee (pas de doublon dans le crontab root).
    try:
        os.makedirs("/etc/cron.d", exist_ok=True)
        with open("/etc/cron.d/continent-ssl", "w", encoding="utf-8") as f:
            f.write("# CONTINENT TUNNEL - renouvellement automatique des certificats TLS\n"
                    "15 03 */3 * * root %s\n" % SSL_RENEW)
        os.chmod("/etc/cron.d/continent-ssl", 0o644)
    except OSError:
        pass
    # Retrait de l'ancienne entree crontab creee par les versions precedentes.
    try:
        cur = _run(["crontab", "-l"], timeout=10).stdout or ""
        if SSL_RENEW in cur:
            lines = [l for l in cur.splitlines() if SSL_RENEW not in l]
            new = "\n".join(lines).rstrip("\n")
            subprocess.run(["crontab", "-"], input=(new + "\n") if new else "",
                           capture_output=True, text=True, timeout=10)
    except Exception:
        pass


def renew_cert(domain=None):
    """Force le renouvellement (ou verifie via --cron) et recharge nginx."""
    domain = (domain or current_domain() or "").strip().lower()
    if not domain:
        return False, "Aucun domaine configure."
    if store.NO_RESTART or os.name == "nt":
        return False, "Renouvellement indisponible hors VPS."
    ok, msg = _ensure_acme()
    if not ok:
        return False, msg
    act = _run(["systemctl", "is-active", "nginx"], timeout=10)
    nginx_was_active = act.returncode == 0
    if nginx_was_active:
        _run(["systemctl", "stop", "nginx"], timeout=30)
        time.sleep(1)
    try:
        before = cert_info().get("not_after")
        res = _run([ACME_SH, "--renew", "-d", domain, "--ecc", "--force",
                    "--home", ACME_HOME], timeout=240)
        out = (res.stdout or "") + (res.stderr or "")
        if res.returncode != 0 and "Skipping" not in out and "not due" not in out.lower():
            return False, "Renouvellement echoue: %s" % _snippet(out)
        ok_i, msg_i = _install_cert(domain)
        if not ok_i:
            return False, msg_i
        after = cert_info().get("not_after")
        if before and after == before and "Skip" in out:
            return True, "Certificat deja a jour (expire le %s)." % after
        return True, "Certificat renouvele (expire le %s)." % after
    finally:
        _run(["systemctl", "start", "nginx"], timeout=20)
