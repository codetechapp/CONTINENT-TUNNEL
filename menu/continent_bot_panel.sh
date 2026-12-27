#!/bin/bash
# CONTINENT TUNNEL - Installation et controle du bot Telegram.
set -u
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
BOT_DIR=/etc/continent_bot

say() { echo "[*] $*"; }

install_bot() {
    mkdir -p "$BOT_DIR"
    local uid token
    while true; do
        read -r -p "  Votre identifiant Telegram (chiffres, min 6) : " uid
        [[ "$uid" =~ ^[0-9]{6,}$ ]] && break
        echo "  Identifiant invalide."
    done
    while true; do
        read -r -s -p "  Token du bot (cache) : " token; echo
        [[ "$token" =~ ^[0-9]+:[A-Za-z0-9_-]{30,}$ ]] && break
        echo "  Format de token invalide."
    done
    umask 077
    cat > "$BOT_DIR/config.json" <<EOF
{
    "bot_token": "$token",
    "super_admin": $uid
}
EOF
    chmod 600 "$BOT_DIR/config.json"
    umask 022
    if [ ! -f "$BOT_DIR/continentbot.py" ]; then
        say "Telechargement du bot..."
        mkdir -p "$BOT_DIR/modules" /opt/continent/lib
        wget -q -O "$BOT_DIR/continentbot.py" "$SERVER_HOST/menu/continentbot.py" || {
            echo "  Echec du telechargement du bot."; return 1; }
        for m in __init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core; do
            wget -q -O "/opt/continent/lib/$m.py" "$SERVER_HOST/module/$m.py"
            wget -q -O "$BOT_DIR/modules/$m.py" "$SERVER_HOST/module/$m.py"
        done
    fi
    chmod +x "$BOT_DIR/continentbot.py"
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
Restart=always
RestartSec=10
KillMode=process
NoNewPrivileges=true
PrivateTmp=true
StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    systemctl enable --now continentbot >/dev/null 2>&1 || true
    systemctl restart continentbot || { echo "  Echec du demarrage du bot."; return 1; }
    echo "  Bot configure et demarre. Super admin : $uid"
    echo "  Le bot partage la meme base que le panel et le terminal."
}

while true; do
    echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - BOT TELEGRAM ━━━━━━━━━━━━━━━━━━┓"
    echo "┃  [1] Installer / configurer le bot                                   ┃"
    echo "┃  [2] Redemarrer le bot                                               ┃"
    echo "┃  [3] Etat du bot                                                     ┃"
    echo "┃  [0] Retour au menu principal                                        ┃"
    echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
    read -r -p "  Choix : " opt
    case "$opt" in
        1|01) install_bot; read -r -p "  Entree pour continuer..." _ ;;
        2|02) systemctl restart continentbot && echo "  Bot redemarre." || echo "  Echec."
              read -r -p "  Entree pour continuer..." _ ;;
        3|03) systemctl status continentbot --no-pager -l 2>/dev/null | head -20
              read -r -p "  Entree pour continuer..." _ ;;
        0|00) exec /usr/local/sbin/menu ;;
        *) ;;
    esac
done
