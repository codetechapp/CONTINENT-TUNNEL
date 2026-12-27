#!/bin/bash
# CONTINENT TUNNEL - genere SHA256SUMS pour les fichiers deployes par update.sh.
# Usage : bash tools/make_sha256sums.sh   (depuis la racine du depot)
set -euo pipefail
cd "$(dirname "$0")/.."

MODULES="__init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core cert_core license_core update_core continent_cli"
MENU_SCRIPTS="menu ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard continent_bot_panel rollback update uninstall"
FILES=(
    version
    update.json
    port_info
    module/nginx.conf
    module/ssl_renew.sh
    module/xray_preprocess.sh
    module/issue.net
    menu/console.py
    menu/continentpanel.py
    menu/continentbot.py
    systemd/continent-auto-update.service
    systemd/continent-auto-update.timer
    systemd/continent-license.service
    systemd/continent-license.timer
    systemd/continent-menu.sh
)
for m in $MODULES; do
    FILES+=("module/$m.py")
done
for s in $MENU_SCRIPTS; do
    FILES+=("menu/$s.sh")
done

for f in "${FILES[@]}"; do
    [ -f "$f" ] || { echo "Fichier manquant : $f" >&2; exit 1; }
done

# Empreintes calculees sur le contenu normalise LF (identique aux blobs GitHub
# et aux fichiers telecharges par update.sh, quel que soit le systeme).
: > SHA256SUMS
for f in "${FILES[@]}"; do
    h=$(sed 's/\r$//' "$f" | sha256sum | awk '{print $1}')
    printf '%s  %s\n' "$h" "$f" >> SHA256SUMS
done
echo "SHA256SUMS genere : ${#FILES[@]} fichiers."
