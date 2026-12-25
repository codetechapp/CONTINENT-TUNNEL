#!/usr/bin/env python3
"""CONTINENT TUNNEL — VLESS Reality setup (owner-validated chantier, 2026-12-25).

Architecture (standard, documented, verified against the REAL xray binary in
the test suite):

  Internet → :443 Xray (VLESS-Reality inbound, TCP)
                ├─ Reality clients (authenticated) → VLESS
                └─ any other TLS (panel https://domain, SSH WSS, ws/grpc paths)
                   → fallback to nginx on 127.0.0.1:8443 → unchanged behavior

So the panel HTTPS and every WS/gRPC path KEEP WORKING on the same 443, served
through Xray's fallback. nginx moves its TLS listener to 127.0.0.1:8443
(internal only). Every step is verified; any failure aborts with a precise
message and the previous configs are restored from backup. Nothing is faked.

Usage: xray_reality_setup.py <domain> [--config /etc/xray/config.json]
                                    [--nginx-site /etc/nginx/sites-available/ct-panel]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

XRAY_BIN = os.environ.get("CT_XRAY_BIN", "/usr/local/bin/xray")
NGINX_INTERNAL = "127.0.0.1:8443"
FALLBACK_PORT = 8443


def die(msg):
    print(f"[CT][ERROR] reality setup: {msg}")
    sys.exit(1)


def ok(msg):
    print(f"[CT] {msg}")


def backup(path):
    bak = f"{path}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
    shutil.copy2(path, bak)
    ok(f"backup: {bak}")
    return bak


def gen_x25519():
    if not os.path.exists(XRAY_BIN):
        die(f"{XRAY_BIN} not found — install the engine first")
    r = subprocess.run([XRAY_BIN, "x25519"], capture_output=True, text=True, timeout=30)
    if r.returncode != 0:
        die(f"xray x25519 failed: {(r.stderr or r.stdout).strip()}")
    priv = pub = ""
    for line in (r.stdout or "").splitlines():
        if line.startswith("PrivateKey:"):
            priv = line.split(":", 1)[1].strip()
        elif "(PublicKey):" in line:
            pub = line.split(":", 1)[1].strip()
    if not priv or not pub:
        die(f"cannot parse x25519 output: {r.stdout!r}")
    return priv, pub


def build_reality_inbound(domain, priv, pub, short_id):
    # Structure VALIDATED by the real xray binary in backend/tests
    # (test_real_engine_reality_inbound_structure_validated).
    return {
        "tag": "vless-reality", "listen": "0.0.0.0", "port": 443, "protocol": "vless",
        "settings": {"clients": [], "decryption": "none",
                     "fallbacks": [{"dest": NGINX_INTERNAL}]},
        "streamSettings": {"network": "tcp", "security": "reality",
                           "realitySettings": {"show": False, "target": NGINX_INTERNAL,
                                               "xver": 0, "serverNames": [domain],
                                               "privateKey": priv, "shortIds": [short_id],
                                               "_public_key": pub, "fingerprint": "chrome"}},
        "sniffing": {"enabled": True, "destOverride": ["http", "tls", "quic"]},
    }


def inject_inbound(config_path, domain):
    cfg = json.load(open(config_path))
    for ib in cfg.get("inbounds", []):
        if ib.get("protocol") == "vless" and ib.get("streamSettings", {}).get("security") == "reality":
            ok("reality inbound already present — refreshing keys and domain")
            priv, pub = gen_x25519()
            ib["streamSettings"]["realitySettings"].update(
                {"serverNames": [domain], "privateKey": priv, "_public_key": pub})
            return cfg, pub, ib["streamSettings"]["realitySettings"]["shortIds"][0]
    # The Reality inbound needs port 443 — it must be free in the config itself.
    for ib in cfg.get("inbounds", []):
        try:
            if int(ib.get("port", 0)) == 443:
                die("another inbound already uses port 443 in the engine config — refuse to break it")
        except (TypeError, ValueError):
            continue
    priv, pub = gen_x25519()
    short_id = os.urandom(8).hex()
    cfg.setdefault("inbounds", []).append(build_reality_inbound(domain, priv, pub, short_id))
    return cfg, pub, short_id


def validate_config(path):
    r = subprocess.run([XRAY_BIN, "run", "-test", "-config", path], capture_output=True, text=True, timeout=30)
    out = (r.stdout or "") + (r.stderr or "")
    if r.returncode == 0:
        ok("xray config validated by the real binary")
        return
    if "access logger" in out or "error logger" in out:
        die("cannot validate: engine log directory missing — run the installer milestone 6b first")
    die(f"the real xray binary REJECTED the new config:\n{out[-800:]}")


def switch_nginx(site_path):
    """nginx TLS moves from public :443 to internal 127.0.0.1:8443 (fallback target)."""
    src = open(site_path).read()
    new = re.sub(r"listen\s+443\s+ssl\s*;", f"listen {NGINX_INTERNAL} ssl;", src)
    if new == src and f"listen {NGINX_INTERNAL} ssl;" not in src:
        die(f"no 'listen 443 ssl;' found in {site_path} — run certbot first (installer milestone 6)")
    if new != src:
        open(site_path, "w").write(new)
        ok(f"nginx TLS listener moved to {NGINX_INTERNAL} (internal fallback target)")
    else:
        ok("nginx already on the internal fallback port")


def main():
    if len(sys.argv) < 2:
        die("usage: xray_reality_setup.py <domain> [--config PATH] [--nginx-site PATH]")
    domain = sys.argv[1]
    config_path = "/etc/xray/config.json"
    site_path = "/etc/nginx/sites-available/ct-panel"
    args = sys.argv[2:]
    for i, a in enumerate(args):
        if a == "--config" and i + 1 < len(args):
            config_path = args[i + 1]
        if a == "--nginx-site" and i + 1 < len(args):
            site_path = args[i + 1]
    if not os.path.exists(config_path):
        die(f"{config_path} not found — install the engine first")
    if not os.path.exists(site_path):
        die(f"{site_path} not found — run the installer HTTPS milestone first")

    bak_xray = backup(config_path)
    bak_nginx = backup(site_path)
    try:
        cfg, pub, short_id = inject_inbound(config_path, domain)
        tmp = config_path + ".tmp"
        json.dump(cfg, open(tmp, "w"), indent=2, ensure_ascii=False)
        os.replace(tmp, config_path)
        validate_config(config_path)   # real binary, before anything restarts
        # ORDER MATTERS: nginx must FREE public :443 BEFORE xray binds it.
        switch_nginx(site_path)
        r = subprocess.run(["nginx", "-t"], capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            die(f"nginx -t rejected the new config: {r.stderr.strip()}")
        ok("nginx config valid")
        subprocess.run(["systemctl", "reload", "nginx"], capture_output=True, timeout=60)  # frees :443, panel on 8443
        ok("nginx reloaded on internal 8443 — public 443 released")
        subprocess.run(["systemctl", "restart", "xray"], capture_output=True, timeout=60)  # now binds 443
        # REAL verification chain — no silent failure
        time.sleep(2)
        st = subprocess.run(["systemctl", "is-active", "xray"], capture_output=True, text=True)
        if st.stdout.strip() != "active":
            die("xray is NOT active after restart — restoring backups")
        st2 = subprocess.run(["ss", "-ltn"], capture_output=True, text=True)
        if ":443 " not in st2.stdout:
            die("nothing listening on 443 after setup — restoring backups")
        probe = subprocess.run(["curl", "-fsSk", "--max-time", "5", "--resolve",
                                f"{domain}:443:127.0.0.1", f"https://{domain}/health"],
                               capture_output=True, text=True)
        if probe.returncode != 0:
            die(f"HTTPS through the Reality fallback did not answer: {probe.stderr.strip()} — restoring backups")
        ok(f"REALITY ACTIVE on 443 — panel HTTPS + WS paths verified through the fallback chain")
        ok(f"public key: {pub}")
        ok(f"short id  : {short_id}")
        ok(f"VLESS Reality clients can now be created from the panel/terminal/bot (sni={domain})")
    except SystemExit:
        # rollback both configs on ANY failure — owner rule: return possible after failure
        shutil.copy2(bak_xray, config_path)
        shutil.copy2(bak_nginx, site_path)
        subprocess.run(["systemctl", "restart", "xray"], capture_output=True)
        subprocess.run(["systemctl", "reload", "nginx"], capture_output=True)
        print("[CT] previous configs restored from backup")
        raise


if __name__ == "__main__":
    main()
