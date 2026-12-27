#!/bin/bash
# CONTINENT TUNNEL - Installation et controle du bot Telegram.
set -u
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
BOT_DIR=/etc/continent_bot
MODULES="__init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core cert_core license_core update_core"

say() { echo "[*] $*"; }

install_bot() {
    mkdir -p "$BOT_DIR/modules" /opt/continent/lib
    local uid token m
    while true; do
        read -r -p "  Votre identifiant Telegram (chiffres, min 6) : " uid || return 0
        [[ "$uid" =~ ^[0-9]{6,}$ ]] && break
        echo "  Identifiant invalide."
    done
    while true; do
        read -r -s -p "  Token du bot (cache) : " token; echo
        [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] && break
        echo "  Format de token invalide."
    done
    umask 077
    python3 - "$BOT_DIR/config.json" "$token" "$uid" <<'PYEOF'
import json
import os
import stat
import sys

path, token, uid = sys.argv[1], sys.argv[2], int(sys.argv[3])
with open(path, "w", encoding="utf-8") as f:
    json.dump({"bot_token": token, "super_admin": uid, "brand": "🜲 CONTINENT TUNNEL"}, f, indent=2)
os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)
PYEOF
    umask 022
    if [ ! -f "$BOT_DIR/continentbot.py" ] || [ ! -f "$BOT_DIR/modules/license_core.py" ]; then
        say "Installation / mise a jour du bot..."
        wget -q -O "$BOT_DIR/continentbot.py" "$SERVER_HOST/menu/continentbot.py" || {
            echo "  Echec du telechargement du bot."; return 1; }
        for m in $MODULES; do
            wget -q -O "/opt/continent/lib/$m.py" "$SERVER_HOST/module/$m.py" || true
            wget -q -O "$BOT_DIR/modules/$m.py" "$SERVER_HOST/module/$m.py" || {
                echo "  Echec module $m."; return 1; }
        done
    fi
    chmod +x "$BOT_DIR/continentbot.py"
    mkdir -p /etc/systemd/system
    cat > /etc/systemd/system/continentbot.service <<'EOF'
[Unit]
Description=CONTINENT TUNNEL Telegram Bot
After=network.target
Wants=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/etc/continent_bot
ExecStart=/usr/bin/python3 -u /etc/continent_bot/continentbot.py
Restart=on-failure
RestartSec=10
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable continentbot >/dev/null 2>&1 || true
    systemctl restart continentbot >/dev/null 2>&1 || true
    sleep 2
    if systemctl is-active --quiet continentbot; then
        echo "  Bot configure et demarre. Super admin : $uid"
        echo "  Le bot partage la meme base que le panel et le terminal."
    else
        echo "  Echec du demarrage du bot. Dernieres lignes :"
        journalctl -u continentbot -n 8 --no-pager 2>/dev/null || true
        return 1
    fi
}

while true; do
    clear 2>/dev/null || true
    echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - BOT TELEGRAM ━━━━━━━━━━━━━━━━━━┓"
    echo "┃  [1] Installer / configurer le bot                                   ┃"
    echo "┃  [2] Redemarrer le bot                                               ┃"
    echo "┃  [3] Etat du bot                                                     ┃"
    echo "┃  [0] Retour au menu principal                                        ┃"
    echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
    read -r -p "  Choix : " opt || exit 0
    case "$opt" in
        1|01) install_bot; read -r -p "  Entree pour continuer..." _ || exit 0 ;;
        2|02) systemctl restart continentbot && echo "  Bot redemarre." || echo "  Echec."
              read -r -p "  Entree pour continuer..." _ || exit 0 ;;
        3|03) systemctl status continentbot --no-pager -l 2>/dev/null | head -20
              read -r -p "  Entree pour continuer..." _ || exit 0 ;;
        0|00|r|R|retour) exit 0 ;;
        *) echo "  Choix invalide (1-3 ou 0)."; sleep 1 ;;
    esac
done
