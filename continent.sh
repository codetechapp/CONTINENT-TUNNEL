#!/bin/bash
# CONTINENT TUNNEL - Installation (VPS Debian/Ubuntu, root).
# Installation locale des composants, backend unifie SQLite, panel web,
# bot Telegram, terminal. Ne modifie pas PATH/HOME/SHELL/LANG/TERM/USER.
set -u

readonly REPO_HOST="github.com"
readonly REPO_USER="codetechapp"
readonly REPO_NAME="CONTINENT-TUNNEL"
readonly REPO_BRANCH="main"
readonly SERVER_HOST="https://raw.githubusercontent.com/${REPO_USER}/${REPO_NAME}/${REPO_BRANCH}"
readonly TIMEZONE="Asia/Kuala_Lumpur"
readonly MODULES="__init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core"
readonly MENU_SCRIPTS="menu ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard continent_bot_panel rollback update uninstall"
readonly LIB=/opt/continent/lib
readonly CLI=/opt/continent/continent_cli.py

TMP=$(mktemp -d /tmp/continent-install.XXXXXX)
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT
MYIP=""
DOMAIN=""

[ "$EUID" -eq 0 ] || { echo "Lancez en root."; exit 1; }

check_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        if [[ "${ID:-}" == "ubuntu" || "${ID:-}" == "debian" ]]; then
            return 0
        fi
        echo "OS non supporte : ${ID:-inconnu} (Debian/Ubuntu requis)."; exit 1
    fi
    echo "OS impossible a detecter."; exit 1
}

check_virt() {
    if command -v systemd-detect-virt >/dev/null 2>&1; then
        [ "$(systemd-detect-virt)" = "openvz" ] && { echo "OpenVZ non supporte."; exit 1; }
    fi
}

preflight() {
    local missing=""
    for c in wget curl python3 systemctl apt-get; do
        command -v "$c" >/dev/null 2>&1 || missing="$missing $c"
    done
    [ -z "$missing" ] || { echo "Outils manquants :$missing"; exit 1; }
    python3 -c 'import sqlite3' || { echo "python3 sqlite3 manquant."; exit 1; }
    wget -q --timeout=10 -O /dev/null "$SERVER_HOST/version" || {
        echo "Depot GitHub inaccessible : $SERVER_HOST"; exit 1; }
    MYIP=$(curl -s --max-time 10 ifconfig.me 2>/dev/null || wget -qO- --timeout=10 ipv4.icanhazip.com 2>/dev/null)
    [ -n "$MYIP" ] || { echo "Impossible de detecter l'IP publique du VPS."; exit 1; }
}

show_terms() {
    clear
    echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - CONDITIONS ━━━━━━━━━━━━━━━━━━━┓"
    echo "┃  Service fourni tel quel (sans garantie).                          ┃"
    echo "┃  Utilisation legale uniquement. Pas de torrent, pas de piratage.   ┃"
    echo "┃  L'equipe n'est pas responsable des pertes de donnees ou fuites.   ┃"
    echo "┃  Les conditions peuvent changer sans preavis.                      ┃"
    echo "┃                                                                    ┃"
    echo "┃  [1] Accepter les conditions                                       ┃"
    echo "┃  [2] Refuser et quitter                                            ┃"
    echo "┃  Auto Script By Continent Team - PPS TECH                          ┃"
    echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
    read -r -p "  Choix : " opt
    case "$opt" in
        1|01) ;;
        *)
            echo "  Conditions refusees. Aucune modification effectuee."
            cleanup
            exit 0
            ;;
    esac
}

ask_domain() {
    clear
    echo "┏━━━━━━━━━━━━━━━━━━ DOMAINE DU SERVEUR ━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓"
    echo "  IP publique detectee : $MYIP"
    echo "  Le domaine doit pointer (enregistrement A) vers cette IP."
    echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
    while true; do
        read -r -p "  Domaine (ex: vpn.example.com) : " host || { echo "  Annule."; exit 0; }
        if [ -z "$host" ]; then echo "  Domaine vide."; continue; fi
        if ! [[ "$host" =~ ^[A-Za-z0-9.-]+\.[A-Za-z]{2,}$ ]]; then
            echo "  Format de domaine invalide."; continue
        fi
        dip=$(getent ahosts "$host" 2>/dev/null | awk '{print $1; exit}')
        if [ "$dip" = "$MYIP" ]; then
            DOMAIN="$host"; break
        fi
        echo "  Le domaine $host pointe vers ${dip:-aucune IP}, pas vers $MYIP."
        read -r -p "  Forcer quand meme ce domaine ? (oui/non) : " force
        case "$force" in oui|o) DOMAIN="$host"; break ;; *) continue ;; esac
    done
    mkdir -p /etc/xray /etc/slowdns
    printf '%s\n' "$DOMAIN" > /etc/xray/domain
    printf '%s\n' "$DOMAIN" > /root/domain
    read -r -p "  NS Domain SlowDNS (optionnel, Entree pour ignorer) : " ns || ns=""
    [ -n "$ns" ] && { printf '%s\n' "$ns" > /etc/slowdns/nsdomain; printf '%s\n' "$ns" > /root/nsdomain; }
    echo "  Domaine enregistre : $DOMAIN"
}

install_repo_config() {
    mkdir -p /etc/continent
    cat > /etc/continent/repo.conf <<EOF
REPO_HOST=${REPO_HOST}
REPO_USER=${REPO_USER}
REPO_NAME=${REPO_NAME}
REPO_BRANCH=${REPO_BRANCH}
SERVER_HOST="${SERVER_HOST}"
EOF
    chmod 644 /etc/continent/repo.conf
}

setup_host_time() {
    local hst
    hst=$(hostname)
    if ! awk '{print $2}' /etc/hosts | grep -qw "$hst"; then
        echo "$MYIP $hst" >> /etc/hosts
    fi
    if [ -f "/usr/share/zoneinfo/$TIMEZONE" ]; then
        ln -fs "/usr/share/zoneinfo/$TIMEZONE" /etc/localtime
    fi
    sysctl -w net.ipv6.conf.all.disable_ipv6=1 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.default.disable_ipv6=1 >/dev/null 2>&1 || true
}

install_packages() {
    echo "[*] Installation des paquets requis..."
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y -qq || { echo "apt-get update a echoue."; exit 1; }
    apt-get install -y -qq \
        screen curl jq bzip2 gzip vnstat coreutils rsyslog iftop zip unzip git \
        apt-transport-https build-essential wget figlet ruby-full python3 python3-pip \
        make cmake net-tools nano sed gnupg bc lsof libsqlite3-dev libz-dev gcc g++ \
        libreadline-dev zlib1g-dev libssl-dev dropbear fail2ban nginx certbot \
        iptables-persistent openssl || { echo "Installation des paquets a echoue."; exit 1; }
    if command -v gem >/dev/null 2>&1; then gem install lolcat >/dev/null 2>&1 || true; fi
    dpkg -s nginx >/dev/null 2>&1 || { echo "nginx absent."; exit 1; }
    python3 -c 'import sqlite3' || { echo "sqlite3 Python absent."; exit 1; }
}

run_scripts() {
    local scripts=("sshws.sh" "xray.sh" "vpn.sh" "websocket.sh" "setup_zivpn.sh" "setup_dns.sh" "setup_udp.sh" "validator.sh")
    mkdir -p "$TMP/core"
    for script in "${scripts[@]}"; do
        echo "[*] $script..."
        if wget -q -O "$TMP/core/$script" "$SERVER_HOST/core/$script"; then
            chmod +x "$TMP/core/$script"
            ( cd "$TMP/core" && bash "./$script" ) || echo "[WARN] $script a signale une erreur."
        else
            echo "[WARN] Telechargement de $script impossible."
        fi
    done
    [ -f /root/nsdomain ] && cp /root/nsdomain /etc/slowdns/nsdomain
}

install_code() {
    echo "[*] Installation du backend, du terminal et du panel..."
    mkdir -p "$LIB" /opt/continent_panel/modules /etc/continent_bot/modules
    local m s
    for m in $MODULES; do
        wget -q -O "$LIB/$m.py" "$SERVER_HOST/module/$m.py" || { echo "Echec module $m"; exit 1; }
        cp -f "$LIB/$m.py" "/opt/continent_panel/modules/$m.py"
        cp -f "$LIB/$m.py" "/etc/continent_bot/modules/$m.py"
    done
    wget -q -O /opt/continent/console.py "$SERVER_HOST/menu/console.py" || { echo "Echec console"; exit 1; }
    wget -q -O "$CLI" "$SERVER_HOST/module/continent_cli.py" || { echo "Echec CLI"; exit 1; }
    wget -q -O /opt/continent_panel/continentpanel.py "$SERVER_HOST/menu/continentpanel.py" || { echo "Echec panel"; exit 1; }
    wget -q -O /etc/continent_bot/continentbot.py "$SERVER_HOST/menu/continentbot.py" || { echo "Echec bot"; exit 1; }
    chmod 755 /opt/continent/console.py "$CLI" /opt/continent_panel/continentpanel.py /etc/continent_bot/continentbot.py
    for s in $MENU_SCRIPTS; do
        wget -q -O "/usr/local/sbin/$s" "$SERVER_HOST/menu/$s.sh" || { echo "Echec commande $s"; exit 1; }
        chmod 755 "/usr/local/sbin/$s"
    done
    ln -sf /usr/local/sbin/menu /usr/local/sbin/continent
    python3 -m py_compile "$LIB"/*.py /opt/continent/console.py "$CLI" \
        /opt/continent_panel/continentpanel.py /etc/continent_bot/continentbot.py || {
        echo "Verification Python echouee."; exit 1; }
    wget -q -O /etc/issue.net "$SERVER_HOST/module/issue.net" || true
    wget -q -O /etc/version "$SERVER_HOST/version" || true
    mkdir -p /etc/xray
    wget -q -O /etc/xray/port_info "$SERVER_HOST/port_info" || true
}

install_panel() {
    echo "[*] Initialisation de la base, du panel et des configurations..."
    local creds
    creds=$(python3 /opt/continent_panel/continentpanel.py --init 2>/dev/null || true)
    mkdir -p /opt/continent_panel
    chmod 700 /opt/continent_panel
    if [ -f /opt/continent_panel/credentials.txt ]; then
        chmod 600 /opt/continent_panel/credentials.txt
    elif [ -n "$creds" ]; then
        printf '%s\n' "$creds" > /opt/continent_panel/credentials.txt
        chmod 600 /opt/continent_panel/credentials.txt
    fi
    python3 /opt/continent_panel/continentpanel.py --migrate >/dev/null 2>&1 || true
    cat > /etc/systemd/system/continentpanel.service <<'EOF'
[Unit]
Description=CONTINENT TUNNEL Web Panel
After=network.target

[Service]
User=root
ExecStart=/usr/bin/python3 /opt/continent_panel/continentpanel.py
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
    if [ -f /etc/nginx/nginx.conf ] && [ ! -f /etc/nginx/nginx.conf.bak-continent ]; then
        cp -f /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak-continent
    fi
    if wget -q -O /etc/nginx/nginx.conf "$SERVER_HOST/module/nginx.conf"; then
        : # configuration avec inclusion des routes generees
    else
        echo "[WARN] Telechargement de nginx.conf impossible."
    fi
    if [ -f /etc/nginx/nginx.conf ]; then
        sed -i "s/server_name \*\.xxxxxx;/server_name ${DOMAIN} *.${DOMAIN};/" /etc/nginx/nginx.conf
    fi
    python3 "$CLI" apply || echo "[WARN] Application Xray incomplete (moteur non installe ?)."
    mkdir -p /etc/nginx/conf.d
    if nginx -t >/dev/null 2>&1; then
        systemctl reload nginx >/dev/null 2>&1 || systemctl restart nginx >/dev/null 2>&1 || true
    else
        echo "[WARN] nginx -t en echec : verifiez /etc/nginx/nginx.conf et /etc/xray/xray.crt."
    fi
    systemctl daemon-reload
    systemctl enable continentpanel >/dev/null 2>&1 || true
    systemctl restart continentpanel || echo "[WARN] Demarrage du panel a verifier."
    echo "  Panel : https://${DOMAIN}/panel/"
    echo "  Identifiants proprietaire : /opt/continent_panel/credentials.txt (root seulement)"
}

install_cron() {
    mkdir -p /etc/cron.d
    cat > /etc/cron.d/continent <<EOF
# CONTINENT TUNNEL : expiration des comptes et quotas (23h55)
55 23 * * * root /usr/bin/python3 ${CLI} expire >/var/log/continent-expiry.log 2>&1
EOF
    chmod 644 /etc/cron.d/continent
}

restart_services() {
    echo "[*] Activation des services..."
    local svc
    for svc in ssh dropbear stunnel5 cron nginx vnstat fail2ban proxy xray runn squid openvpn ohp zivpn dnstt udp-custom; do
        if systemctl list-unit-files 2>/dev/null | grep -q "^${svc}\.service"; then
            systemctl enable "$svc" >/dev/null 2>&1 || true
            systemctl restart "$svc" >/dev/null 2>&1 || echo "[WARN] $svc n'a pas redemarre."
        fi
    done
    for svc in badvpn@7100 badvpn@7200 badvpn@7300; do
        if systemctl list-unit-files 2>/dev/null | grep -q "^${svc}\.service"; then
            systemctl enable --now "$svc" >/dev/null 2>&1 || true
            systemctl restart "$svc" >/dev/null 2>&1 || true
        fi
    done
}

enable_bbr() {
    sysctl -w net.core.default_qdisc=fq >/dev/null 2>&1 || true
    sysctl -w net.ipv4.tcp_congestion_control=bbr >/dev/null 2>&1 || true
    grep -q "net.core.default_qdisc" /etc/sysctl.conf 2>/dev/null || echo "net.core.default_qdisc = fq" >> /etc/sysctl.conf
    grep -q "net.ipv4.tcp_congestion_control" /etc/sysctl.conf 2>/dev/null || echo "net.ipv4.tcp_congestion_control = bbr" >> /etc/sysctl.conf
    sysctl -p >/dev/null 2>&1 || true
}

summary() {
    clear
    echo "┏━━━━━━━━━━━━━━━━━━ INSTALLATION TERMINEE ━━━━━━━━━━━━━━━━━━━━━━━━━━┓"
    echo "┃  Domaine : ${DOMAIN}"
    echo "┃  IP VPS  : ${MYIP}"
    echo "┃  Panel   : https://${DOMAIN}/panel/  (identifiants : /opt/continent_panel/credentials.txt)"
    echo "┃  Terminal: menu  ou  continent"
    echo "┃  Bot     : continent_bot_panel (option 19 du menu)"
    echo "┃  Ports   : /etc/xray/port_info  (commande : port)"
    echo "┃  Sauvegarde/restauration : option 21 du menu"
    echo "┃  Les services sont demarres. Redemarrez le VPS plus tard si necessaire."
    echo "┃  Auto Script By Continent Team - PPS TECH"
    echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
}

main() {
    check_os
    check_virt
    preflight
    show_terms
    ask_domain
    install_repo_config
    setup_host_time
    install_packages
    run_scripts
    install_code
    install_panel
    install_cron
    enable_bbr
    restart_services
    summary
}

main
