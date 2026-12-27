#!/bin/bash
# CONTINENT TUNNEL - installation SSH / Dropbear / Stunnel5 / WebSocket / nginx.
# Idempotent : ne modifie pas PAM, ne cree pas de redemarrage planifie,
# ne lance pas apt upgrade, ne modifie pas /etc/profile.
set -u
export DEBIAN_FRONTEND=noninteractive
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"

log() { echo "[*] $*"; }
apt_install() {
    local pkgs=() p
    for p in "$@"; do
        dpkg -s "$p" >/dev/null 2>&1 || pkgs+=("$p")
    done
    [ ${#pkgs[@]} -eq 0 ] && return 0
    apt-get update -y -qq >/dev/null 2>&1 || true
    apt-get install -y -qq "${pkgs[@]}"
}

setup_variables() {
    MYIP=$(curl -s --max-time 8 ifconfig.me 2>/dev/null || wget -qO- --timeout=8 ipv4.icanhazip.com 2>/dev/null || true)
    NET=$(ip -o -4 route show to default | awk '{print $5}' | head -1)
}

configure_nginx() {
    apt_install nginx || { echo "[ERROR] nginx non installe."; return 1; }
    rm -f /etc/nginx/sites-enabled/default /etc/nginx/sites-available/default /etc/nginx/conf.d/default.conf
    mkdir -p /etc/nginx/conf.d
    if [ -f /etc/nginx/nginx.conf ] && grep -q "continent_routes.conf" /etc/nginx/nginx.conf; then
        log "nginx.conf CONTINENT TUNNEL deja present : conservation."
    else
        [ -f /etc/nginx/nginx.conf ] && cp -f /etc/nginx/nginx.conf /etc/nginx/nginx.conf.bak-continent
        wget -q -O /etc/nginx/nginx.conf "${SERVER_HOST}/module/nginx.conf" || { echo "[ERROR] nginx.conf introuvable."; return 1; }
        local dom=""
        [ -f /etc/xray/domain ] && dom=$(cat /etc/xray/domain 2>/dev/null | tr -d '\r\n')
        [ -z "$dom" ] && [ -f /root/domain ] && dom=$(cat /root/domain 2>/dev/null | tr -d '\r\n')
        [ -n "$dom" ] && sed -i "s/server_name \*\\.xxxxxx;/server_name *.${dom};/" /etc/nginx/nginx.conf
    fi
    chmod 644 /etc/nginx/nginx.conf
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable nginx >/dev/null 2>&1 || true
    if nginx -t >/dev/null 2>&1; then
        systemctl restart nginx >/dev/null 2>&1 || true
    else
        echo "[WARN] nginx -t en echec (certificat absent ? il sera emis a l'etape SSL)."
    fi
}

setup_web_directories() {
    mkdir -p /home/vps/public_html
    [ -f /home/vps/public_html/index.html ] || wget -q -O /home/vps/public_html/index.html "${SERVER_HOST}/module/index" || true
    chown -R www-data:www-data /home/vps/public_html
}

install_badvpn() {
    if [ ! -x /usr/bin/badvpn-udpgw ]; then
        wget -q -O /usr/bin/badvpn-udpgw "${SERVER_HOST}/module/newudpgw" || { echo "[WARN] badvpn non telecharge."; return 0; }
        chmod +x /usr/bin/badvpn-udpgw
    fi
    wget -q -O /etc/systemd/system/badvpn@.service "${SERVER_HOST}/module/badvpn@.service" || true
    systemctl daemon-reload >/dev/null 2>&1 || true
    local p
    for p in 7100 7200 7300; do
        systemctl enable --now "badvpn@${p}" >/dev/null 2>&1 || true
    done
}

configure_ssh_dropbear() {
    apt_install dropbear || { echo "[ERROR] dropbear non installe."; return 1; }
    if grep -q "^PasswordAuthentication" /etc/ssh/sshd_config; then
        sed -i 's/^PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config
    else
        echo "PasswordAuthentication yes" >> /etc/ssh/sshd_config
    fi
    if ! grep -q "^Port 22$" /etc/ssh/sshd_config && ! grep -q "^Port " /etc/ssh/sshd_config; then
        echo "Port 22" >> /etc/ssh/sshd_config
    fi
    cat > /etc/default/dropbear <<'EOF'
NO_START=0
DROPBEAR_PORT=109
DROPBEAR_EXTRA_ARGS="-p 143"
DROPBEAR_BANNER="/etc/issue.net"
DROPBEAR_RECEIVE_WINDOW=65536
EOF
    grep -q "/bin/false" /etc/shells || echo "/bin/false" >> /etc/shells
    grep -q "/usr/sbin/nologin" /etc/shells || echo "/usr/sbin/nologin" >> /etc/shells
    systemctl enable dropbear >/dev/null 2>&1 || true
    systemctl restart dropbear >/dev/null 2>&1 || true
    systemctl restart ssh >/dev/null 2>&1 || systemctl restart sshd >/dev/null 2>&1 || true
}

configure_stunnel() {
    local version="5.77"
    local url="${SERVER_HOST}/core/stunnel-${version}.tar.gz"
    local etc_dir="/etc/stunnel5"
    local bin="/usr/local/bin/stunnel5"
    local conf="$etc_dir/stunnel5.conf"
    local pem="$etc_dir/stunnel5.pem"
    local unit="/etc/systemd/system/stunnel5.service"
    if [ ! -x "$bin" ]; then
        log "Compilation de stunnel5 ${version}..."
        apt_install build-essential libssl-dev libwrap0-dev zlib1g-dev unzip wget || return 1
        local tmp; tmp=$(mktemp -d /tmp/stunnel-build.XXXXXX)
        if ! wget -q -O "$tmp/stunnel.tar.gz" "$url"; then
            echo "[WARN] stunnel non telecharge, installation ignoree."
            rm -rf "$tmp"; return 0
        fi
        ( cd "$tmp" && tar xzf stunnel.tar.gz && cd "stunnel-${version}" && ./configure --prefix=/usr/local >/dev/null && make -j"$(nproc)" >/dev/null && make install >/dev/null ) || {
            echo "[WARN] Compilation stunnel5 en echec."
            rm -rf "$tmp"; return 0
        }
        cp -f /usr/local/bin/stunnel "$bin" && chmod 755 "$bin"
        rm -rf "$tmp"
    fi
    mkdir -p "$etc_dir"
    if [ -f /etc/xray/xray.crt ] && [ -f /etc/xray/xray.key ]; then
        cat /etc/xray/xray.key /etc/xray/xray.crt > "$pem"
    elif [ ! -f "$pem" ]; then
        openssl req -new -x509 -days 1095 -nodes \
            -subj "/C=MY/ST=Selangor/L=ShahAlam/O=ppstech/OU=stunnel/CN=$(hostname -f 2>/dev/null || hostname)" \
            -out "$etc_dir/stunnel.crt" -keyout "$etc_dir/stunnel.key" >/dev/null 2>&1
        cat "$etc_dir/stunnel.key" "$etc_dir/stunnel.crt" > "$pem"
    fi
    chmod 600 "$pem"
    cat > "$conf" <<EOF
cert = $pem
client = no
foreground = yes
socket = a:SO_REUSEADDR=1
socket = l:TCP_NODELAY=1
socket = r:TCP_NODELAY=1
[dropbear-447]
accept = 447
connect = 127.0.0.1:109
[openssh-777]
accept = 777
connect = 127.0.0.1:22
[openvpn-442]
accept = 442
connect = 127.0.0.1:1194
EOF
    cat > "$unit" <<EOF
[Unit]
Description=Stunnel5 Service
Documentation=https://stunnel.org
After=network.target
[Service]
ExecStart=$bin $conf
Restart=on-failure
[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable stunnel5 >/dev/null 2>&1 || true
    systemctl restart stunnel5 >/dev/null 2>&1 || systemctl start stunnel5 >/dev/null 2>&1 || true
}

setup_firewall() {
    apt_install iptables-persistent ipset >/dev/null 2>&1 || apt_install iptables-persistent >/dev/null 2>&1 || true
    local t
    for t in "get_peers" "announce_peer" "find_node" "BitTorrent" "BitTorrent protocol" "peer_id=" ".torrent" "announce.php?passkey=" "torrent" "announce" "info_hash"; do
        iptables -C FORWARD -m string --string "$t" --algo bm -j DROP 2>/dev/null || \
            iptables -A FORWARD -m string --string "$t" --algo bm -j DROP 2>/dev/null || true
    done
    iptables-save > /etc/iptables.up.rules 2>/dev/null || true
    if command -v netfilter-persistent >/dev/null 2>&1; then
        netfilter-persistent save >/dev/null 2>&1 || true
    fi
}

update_banner() {
    wget -q -O /etc/issue.net "${SERVER_HOST}/module/issue.net" || true
    grep -q "Banner /etc/issue.net" /etc/ssh/sshd_config || echo "Banner /etc/issue.net" >> /etc/ssh/sshd_config
    [ -f /etc/default/dropbear ] && sed -i 's@DROPBEAR_BANNER=""@DROPBEAR_BANNER="/etc/issue.net"@g' /etc/default/dropbear
}

install_ws_scripts() {
    wget -qO /usr/bin/ws-com "$SERVER_HOST/module/ws-com" || { echo "[WARN] ws-com non telecharge."; return 0; }
    chmod +x /usr/bin/ws-com
    wget -qO /usr/bin/config.yaml "$SERVER_HOST/module/config.yaml" || true
    wget -qO /etc/systemd/system/proxy.service "$SERVER_HOST/module/proxy.service" || true
    if [ -f /etc/systemd/system/edu.service ]; then
        systemctl disable --now edu.service >/dev/null 2>&1 || true
        rm -f /etc/systemd/system/edu.service /usr/bin/ws
    fi
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable proxy.service >/dev/null 2>&1 || true
    systemctl restart proxy.service >/dev/null 2>&1 || true
}

restart_services() {
    systemctl restart ssh >/dev/null 2>&1 || systemctl restart sshd >/dev/null 2>&1 || true
    systemctl restart dropbear >/dev/null 2>&1 || true
    command -v fail2ban-server >/dev/null 2>&1 && systemctl restart fail2ban >/dev/null 2>&1 || true
    if nginx -t >/dev/null 2>&1; then systemctl restart nginx >/dev/null 2>&1 || true; fi
}

main() {
    setup_variables
    configure_ssh_dropbear
    configure_nginx
    setup_web_directories
    install_badvpn
    configure_stunnel
    setup_firewall
    update_banner
    install_ws_scripts
    restart_services
    echo "[*] SSH / Dropbear / Stunnel5 / WebSocket installes."
}

main
