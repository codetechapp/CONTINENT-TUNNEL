#!/bin/bash
# CONTINENT TUNNEL - Mise a jour sure : sauvegarde, telechargement verifie,
# installation atomique, migrations, redemarrage cible, controle sante, rollback.
set -o pipefail

[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
MODULES="__init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core"
MENU_SCRIPTS="menu ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard continent_bot_panel rollback update uninstall"
BACKUP_DIR=/var/backups/continent
LIB=/opt/continent/lib
CLI=/opt/continent/continent_cli.py
STAMP=$(date +%Y%m%d-%H%M%S)
TMP=$(mktemp -d /tmp/continent-update.XXXXXX)
CODE_BK="$BACKUP_DIR/update-code-$STAMP.tar.gz"
PRE_BACKUP=""
FAILED=0

cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT

say() { echo "[*] $*"; }
ok()  { echo "    OK: $*"; }
err() { echo "    ECHEC: $*"; FAILED=1; }

rollback_update() {
    echo "[!] Echec de la mise a jour : retour a la version precedente."
    if [ -f "$CODE_BK" ]; then
        tar xzf "$CODE_BK" -C / 2>/dev/null && echo "[*] Code precedent restaure."
    fi
    if [ -n "$PRE_BACKUP" ] && [ -f "$CLI" ] && [ -f "$PRE_BACKUP" ]; then
        python3 "$CLI" backup restore "$PRE_BACKUP" >/dev/null 2>&1 && echo "[*] Base precedente restauree."
    fi
    systemctl daemon-reload >/dev/null 2>&1
    systemctl restart continentpanel >/dev/null 2>&1
    systemctl try-restart continentbot >/dev/null 2>&1
    systemctl restart xray >/dev/null 2>&1
    nginx -t >/dev/null 2>&1 && systemctl reload nginx >/dev/null 2>&1
    exit 1
}

clear
echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - MISE A JOUR ━━━━━━━━━━━━━━━━━━┓"
echo "┃  Sauvegarde, verification, installation, sante, rollback si echec. ┃"
echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"

# 1. Sauvegarde du code et de la base avant toute modification.
mkdir -p "$BACKUP_DIR"
FILES=()
[ -d /opt/continent ] && FILES+=(opt/continent)
[ -d /opt/continent_panel ] && FILES+=(opt/continent_panel)
[ -d /etc/continent_bot ] && FILES+=(etc/continent_bot)
[ -d /etc/continent ] && FILES+=(etc/continent)
for s in $MENU_SCRIPTS continent; do
    [ -e "/usr/local/sbin/$s" ] && FILES+=("usr/local/sbin/$s")
done
[ -f /etc/nginx/nginx.conf ] && FILES+=(etc/nginx/nginx.conf)
if [ ${#FILES[@]} -gt 0 ]; then
    tar czf "$CODE_BK" -C / \
        --exclude='config.json' --exclude='credentials.txt' --exclude='*.db' --exclude='*.db-wal' \
        --exclude='*.db-shm' --exclude='__pycache__' --exclude='*.pyc' "${FILES[@]}" 2>/dev/null
    chmod 600 "$CODE_BK"
fi
if [ -f "$CLI" ] && [ -f /etc/continent/continent.db ]; then
    PRE_BACKUP=$(python3 "$CLI" backup create --note "avant mise a jour" 2>/dev/null | \
        python3 -c 'import sys,json; print(json.load(sys.stdin).get("file",""))' 2>/dev/null)
fi
say "Sauvegarde code : $CODE_BK"
[ -n "$PRE_BACKUP" ] && say "Sauvegarde base : $PRE_BACKUP"

# 2. Telechargement de tous les fichiers dans un dossier temporaire.
mkdir -p "$TMP/module" "$TMP/menu"
say "Telechargement depuis le depot..."
for m in $MODULES; do
    wget -q -O "$TMP/module/$m.py" "$SERVER_HOST/module/$m.py" || err "module/$m.py"
done
for s in $MENU_SCRIPTS; do
    wget -q -O "$TMP/menu/$s.sh" "$SERVER_HOST/menu/$s.sh" || err "menu/$s.sh"
done
for f in continentpanel.py continentbot.py console.py; do
    wget -q -O "$TMP/menu/$f" "$SERVER_HOST/menu/$f" || err "menu/$f"
done
wget -q -O "$TMP/continent_cli.py" "$SERVER_HOST/module/continent_cli.py" || err "continent_cli.py"
wget -q -O "$TMP/nginx.conf" "$SERVER_HOST/module/nginx.conf" || err "module/nginx.conf"
wget -q -O "$TMP/issue.net" "$SERVER_HOST/module/issue.net" || err "module/issue.net"
wget -q -O "$TMP/version" "$SERVER_HOST/version" || err "version"
wget -q -O "$TMP/port_info" "$SERVER_HOST/port_info" || err "port_info"
if [ "$FAILED" -ne 0 ]; then
    err "Telechargement incomplet : aucune modification appliquee."
    exit 1
fi

# 3. Verification syntaxique avant installation.
python3 -m py_compile "$TMP"/module/*.py "$TMP/menu/continentpanel.py" \
    "$TMP/menu/continentbot.py" "$TMP/menu/console.py" "$TMP/continent_cli.py" || {
    err "Syntaxe Python invalide : aucune modification appliquee."; exit 1; }
for s in $MENU_SCRIPTS; do
    bash -n "$TMP/menu/$s.sh" || { err "Syntaxe shell invalide: menu/$s.sh"; exit 1; }
done
ok "Fichiers telecharges et verifies."

# 4. Installation.
mkdir -p "$LIB" /opt/continent_panel/modules /etc/continent_bot/modules /etc/continent
for m in $MODULES; do
    install -m 644 "$TMP/module/$m.py" "$LIB/$m.py" || rollback_update
    install -m 644 "$TMP/module/$m.py" /opt/continent_panel/modules/"$m.py"
    install -m 644 "$TMP/module/$m.py" /etc/continent_bot/modules/"$m.py"
done
install -m 755 "$TMP/menu/console.py" /opt/continent/console.py
install -m 755 "$TMP/continent_cli.py" "$CLI"
install -m 755 "$TMP/menu/continentpanel.py" /opt/continent_panel/continentpanel.py
install -m 755 "$TMP/menu/continentbot.py" /etc/continent_bot/continentbot.py
for s in $MENU_SCRIPTS; do
    install -m 755 "$TMP/menu/$s.sh" "/usr/local/sbin/$s" || rollback_update
done
ln -sf /usr/local/sbin/menu /usr/local/sbin/continent
if [ -f /etc/nginx/nginx.conf ]; then
    cp -f /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak-continent
    install -m 644 "$TMP/nginx.conf" /etc/nginx/nginx.conf
fi
install -m 644 "$TMP/issue.net" /etc/issue.net
install -m 644 "$TMP/version" /etc/version
mkdir -p /etc/xray
install -m 644 "$TMP/port_info" /etc/xray/port_info
ok "Code installe."

# 5. Migrations + configuration (idempotent).
python3 /opt/continent_panel/continentpanel.py --init >/dev/null 2>&1 || true
python3 /opt/continent_panel/continentpanel.py --migrate >/dev/null 2>&1 || true
if ! python3 "$CLI" apply; then
    rollback_update
fi
ok "Configuration Xray et routes nginx appliquees."

# 6. Verification nginx + sante, redemarrage cible uniquement.
if [ -f /etc/nginx/nginx.conf ]; then
    if ! nginx -t >/dev/null 2>&1; then
        err "nginx -t refuse la configuration."
        rollback_update
    fi
fi
systemctl daemon-reload >/dev/null 2>&1
systemctl try-restart continentpanel >/dev/null 2>&1
if systemctl is-enabled continentbot >/dev/null 2>&1; then
    systemctl restart continentbot >/dev/null 2>&1
fi
systemctl reload nginx >/dev/null 2>&1

HEALTH=1
for i in 1 2 3 4 5; do
    if python3 - <<'PY' >/dev/null 2>&1
import json, urllib.request
with urllib.request.urlopen("http://127.0.0.1:8787/api/health", timeout=2) as r:
    d = json.loads(r.read().decode())
    raise SystemExit(0 if d.get("ok") else 1)
PY
    then HEALTH=0; break; fi
    sleep 1
done
if [ "$HEALTH" -ne 0 ] && systemctl is-active continentpanel >/dev/null 2>&1; then
    err "Le panel ne repond pas au controle sante."
    rollback_update
fi
if [ -f /etc/xray/config.json ]; then
    python3 -c 'import json,sys; json.load(open(sys.argv[1], encoding="utf-8"))' /etc/xray/config.json \
        || { err "Config Xray invalide."; rollback_update; }
fi
ok "Controle sante OK."

# 7. Menage des anciennes archives de code (10 max).
ls -1t "$BACKUP_DIR"/update-code-*.tar.gz 2>/dev/null | tail -n +11 | xargs -r rm -f

echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
echo "[*] Mise a jour terminee. Commandes : menu / continent"
