#!/bin/bash
# CONTINENT TUNNEL - installation de Xray, acme.sh (certificats) et nginx.
# Ne demande pas le domaine ici : il est valide avant (licence puis domaine).
set -u
export DEBIAN_FRONTEND=noninteractive
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"

log() { printf '%b\n' "[INFO] $*"; }
err() { printf '%b\n' "[ERROR] $*" >&2; exit 1; }

apt_install() {
    local pkgs=() p
    for p in "$@"; do
        dpkg -s "$p" >/dev/null 2>&1 || pkgs+=("$p")
    done
    [ ${#pkgs[@]} -eq 0 ] && return 0
    apt-get update -y -qq >/dev/null 2>&1 || true
    apt-get install -y -qq "${pkgs[@]}"
}

setup_environment() {
    log "Preparation de l'environnement"
    MYIP=$(curl -s --max-time 8 ifconfig.me 2>/dev/null || wget -qO- --timeout=8 ipv4.icanhazip.com 2>/dev/null || echo "0.0.0.0")
    mkdir -p /etc/xray /run/xray /var/log/xray
    apt_install iptables iptables-persistent curl wget || true
}

setup_ntp_chrony() {
    log "Synchronisation de l'heure"
    apt_install chrony >/dev/null 2>&1 || true
    if systemctl list-unit-files 2>/dev/null | grep -q '^chrony.service'; then
        systemctl enable --now chrony >/dev/null 2>&1 || true
    elif systemctl list-unit-files 2>/dev/null | grep -q '^chronyd.service'; then
        systemctl enable --now chronyd >/dev/null 2>&1 || true
    fi
    if [ -d /usr/share/zoneinfo/Asia/Kuala_Lumpur ]; then
        timedatectl set-timezone Asia/Kuala_Lumpur >/dev/null 2>&1 || true
    fi
}

install_dependencies() {
    log "Installation des dependances Xray"
    apt_install curl socat xz-utils wget apt-transport-https gnupg dnsutils lsb-release unzip pwgen openssl netcat-openbsd cron bash-completion zip || true
}

install_xray() {
    log "Installation de Xray"
    mkdir -p /run/xray /var/log/xray /etc/xray
    chown www-data:www-data /run/xray 2>/dev/null || true
    chown -R www-data:www-data /var/log/xray 2>/dev/null || true
    chmod 755 /var/log/xray
    local f
    for f in access.log error.log access2.log error2.log; do
        [ -f "/var/log/xray/$f" ] || touch "/var/log/xray/$f"
    done
    chown www-data:www-data /var/log/xray/*.log 2>/dev/null || true
    local tmpzip="/tmp/Xray-linux-64.zip"
    wget -q -O "$tmpzip" "${SERVER_HOST}/module/external/xray/Xray-linux-64.zip" || err "Telechargement Xray impossible."
    wget -q -O "${tmpzip}.sha256" "${SERVER_HOST}/module/external/xray/Xray-linux-64.zip.sha256" || err "Somme SHA-256 Xray introuvable."
    local exp_sum got_sum
    exp_sum=$(awk '{print $1}' "${tmpzip}.sha256")
    got_sum=$(sha256sum "$tmpzip" | awk '{print $1}')
    if [ "$exp_sum" != "$got_sum" ]; then
        rm -f "$tmpzip" "${tmpzip}.sha256"
        err "Somme SHA-256 Xray incorrecte."
    fi
    unzip -oq "$tmpzip" -d /tmp || err "Extraction Xray impossible."
    install -m 755 /tmp/xray /usr/local/bin/xray
    rm -f "$tmpzip" "${tmpzip}.sha256" /tmp/xray
    [ -x /usr/local/bin/xray ] || err "Binaire Xray absent."
    log "Xray installe."
}

prepare_acme() {
    log "Preparation d'acme.sh (certificats Let's Encrypt)"
    mkdir -p /root/.acme.sh
    if [ ! -s /root/.acme.sh/acme.sh ]; then
        wget -q -O /root/.acme.sh/acme.sh "${SERVER_HOST}/module/external/acme/acme.sh" || { echo "[WARN] acme.sh non telecharge."; return 0; }
    fi
    chmod 700 /root/.acme.sh/acme.sh
    local sha_file=/tmp/acme.sh.sha256
    if wget -q -O "$sha_file" "${SERVER_HOST}/module/external/acme/acme.sh.sha256"; then
        local exp got
        exp=$(awk '{print $1}' "$sha_file")
        got=$(sha256sum /root/.acme.sh/acme.sh | awk '{print $1}')
        rm -f "$sha_file"
        if [ "$exp" != "$got" ]; then
            echo "[WARN] acme.sh : somme SHA-256 inattendue."
            return 0
        fi
    fi
    /root/.acme.sh/acme.sh --set-default-ca --server letsencrypt >/dev/null 2>&1 || true
    if wget -q -O /usr/local/bin/ssl_renew.sh "${SERVER_HOST}/module/ssl_renew.sh"; then
        chmod 755 /usr/local/bin/ssl_renew.sh
    fi
    # Tache de renouvellement dans /etc/cron.d (pas de modification du crontab root).
    mkdir -p /etc/cron.d
    cat > /etc/cron.d/continent-ssl <<'EOF'
# CONTINENT TUNNEL - renouvellement automatique des certificats TLS
15 3 */3 * * root /usr/local/bin/ssl_renew.sh
EOF
    chmod 644 /etc/cron.d/continent-ssl
}

configure_xray() {
    log "Installation des unites systemd Xray"
    mkdir -p /home/vps/public_html
    [ -f /etc/xray/config.json ] || wget -q -O /etc/xray/config.json "${SERVER_HOST}/module/config.json" || true
    chmod 644 /etc/xray/config.json 2>/dev/null || true
    chown root:root /etc/xray/config.json 2>/dev/null || true
    wget -q -O /etc/systemd/system/xray.service "${SERVER_HOST}/module/xray.service" || true
    wget -q -O /usr/local/bin/xray-preprocess.sh "${SERVER_HOST}/module/xray_preprocess.sh" || true
    chmod 755 /usr/local/bin/xray-preprocess.sh 2>/dev/null || true
    wget -q -O /etc/systemd/system/runn.service "${SERVER_HOST}/module/runn.service" || true
    systemctl daemon-reload >/dev/null 2>&1 || true
    rm -rf /etc/systemd/system/xray.service.d /etc/systemd/system/xray@.service
}

configure_nginx() {
    log "Configuration nginx"
    apt_install nginx || err "nginx non installe."
    local domain=""
    [ -f /etc/xray/domain ] && domain=$(tr -d '\r\n' < /etc/xray/domain)
    if [ -z "$domain" ] && [ -f /root/domain ]; then
        domain=$(tr -d '\r\n' < /root/domain)
        mkdir -p /etc/xray && printf '%s\n' "$domain" > /etc/xray/domain
    fi
    if [ -f /etc/nginx/nginx.conf ] && grep -q "continent_routes.conf" /etc/nginx/nginx.conf; then
        log "nginx.conf CONTINENT TUNNEL deja present : conservation."
    else
        [ -f /etc/nginx/nginx.conf ] && cp -f /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak-continent
        wget -q -O /etc/nginx/nginx.conf "${SERVER_HOST}/module/nginx.conf" || err "nginx.conf introuvable."
    fi
    if [ -n "$domain" ]; then
        sed -i "s/server_name \*\\.xxxxxx;/server_name *.${domain};/" /etc/nginx/nginx.conf
    fi
    chmod 644 /etc/nginx/nginx.conf
    systemctl daemon-reload >/dev/null 2>&1 || true
}

restart_services() {
    log "Activation des services Xray/nginx"
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable xray nginx >/dev/null 2>&1 || true
    systemctl enable runn >/dev/null 2>&1 || true
    systemctl restart runn >/dev/null 2>&1 || true
    systemctl restart xray >/dev/null 2>&1 || echo "[WARN] xray n'a pas demarre (certificat ou configuration a finaliser)."
    if nginx -t >/dev/null 2>&1; then
        systemctl restart nginx >/dev/null 2>&1 || true
    else
        echo "[WARN] nginx -t en echec : le certificat sera finalise a l'etape SSL."
    fi
}

finalize() {
    [ -f /root/domain ] && cp -f /root/domain /etc/xray/domain 2>/dev/null || true
    echo "[*] Xray, acme.sh et nginx prets."
}

main() {
    setup_environment
    setup_ntp_chrony
    install_dependencies
    install_xray
    prepare_acme
    configure_xray
    configure_nginx
    restart_services
    finalize
}

main
