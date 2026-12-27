#!/bin/bash
# CONTINENT TUNNEL - OpenVPN (TCP 1194 / UDP 2200), Squid (3128/8080), OHP (8000).
# Idempotent : pas d'apt upgrade, pas de modification de l'historique shell.
set -u
export DEBIAN_FRONTEND=noninteractive
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
MYIP=$(curl -s --max-time 8 ifconfig.me 2>/dev/null || wget -qO- --timeout=8 ipv4.icanhazip.com 2>/dev/null || echo "0.0.0.0")
PORT_OVPN_TCP=1194
PORT_OVPN_UDP=2200
PORT_SQUID=3128
PORT_OHP=8000
DTC=$(ip -o -4 route show to default | awk '{print $5}' | head -1)

apt_install() {
    local pkgs=() p
    for p in "$@"; do
        dpkg -s "$p" >/dev/null 2>&1 || pkgs+=("$p")
    done
    [ ${#pkgs[@]} -eq 0 ] && return 0
    apt-get update -y -qq >/dev/null 2>&1 || true
    apt-get install -y -qq "${pkgs[@]}"
}

install_packages() {
    apt_install openvpn easy-rsa unzip iptables-persistent squid || return 1
    mkdir -p /home/vps/public_html
    rm -f /home/vps/public_html/*.ovpn 2>/dev/null || true
}

config_squid() {
    local conf="/etc/squid/squid.conf"
    cat > "$conf" <<EOF
acl manager proto cache_object
acl localhost src 127.0.0.1/32 ::1
acl to_localhost dst 127.0.0.0/8 0.0.0.0/32 ::1
acl SSL_ports port 442
acl Safe_ports port 21 70 80 210 443 280 488 591 777 1025-65535
acl CONNECT method CONNECT
acl SSH dst $MYIP
http_access allow SSH
http_access allow manager localhost
http_access deny manager
http_access allow localhost
http_access deny all
http_port 8080
http_port $PORT_SQUID
coredump_dir /var/spool/squid
visible_hostname CONTINENT-TUNNEL
EOF
    systemctl enable squid >/dev/null 2>&1 || true
    systemctl restart squid >/dev/null 2>&1 || true
}

setup_openvpn() {
    if [ ! -f /etc/openvpn/server/server-tcp-${PORT_OVPN_TCP}.conf ] && [ ! -d /etc/openvpn/server/easy-rsa ]; then
        mkdir -p /etc/openvpn/server/easy-rsa
        ( cd /etc/openvpn && wget -q -O vpn.zip "${SERVER_HOST}/module/vpn.zip" && unzip -o vpn.zip >/dev/null && rm -f vpn.zip ) || {
            echo "[WARN] Archive OpenVPN non telechargee."
            return 0
        }
        chown -R root:root /etc/openvpn/server/easy-rsa
    fi
    mkdir -p /usr/lib/openvpn
    if [ -f /usr/lib/x86_64-linux-gnu/openvpn/plugins/openvpn-plugin-auth-pam.so ]; then
        cp -f /usr/lib/x86_64-linux-gnu/openvpn/plugins/openvpn-plugin-auth-pam.so /usr/lib/openvpn/openvpn-plugin-auth-pam.so
    fi
    [ -f /etc/default/openvpn ] && sed -i 's/#AUTOSTART="all"/AUTOSTART="all"/g' /etc/default/openvpn
    local u
    for u in "openvpn-server@server-tcp-${PORT_OVPN_TCP}" "openvpn-server@server-udp-${PORT_OVPN_UDP}"; do
        systemctl list-unit-files 2>/dev/null | grep -q "^${u}.service" && systemctl enable --now "$u" >/dev/null 2>&1 || true
    done
    echo 1 > /proc/sys/net/ipv4/ip_forward 2>/dev/null || true
    if grep -q '^#\?net.ipv4.ip_forward' /etc/sysctl.conf 2>/dev/null; then
        sed -i 's/^#\?net.ipv4.ip_forward.*/net.ipv4.ip_forward=1/' /etc/sysctl.conf
    else
        echo 'net.ipv4.ip_forward=1' >> /etc/sysctl.conf
    fi
}

make_client_conf() {
    local file=$1 proto=$2 port=$3
    [ -f /etc/openvpn/server/ca.crt ] || { echo "[WARN] ca.crt OpenVPN absent, profil $file ignore."; return 0; }
    cat > "/etc/openvpn/${file}.ovpn" <<EOF
setenv FRIENDLY_NAME "OVPN VPN CONTINENT TUNNEL"
setenv CLIENT_CERT 0
client
dev tun
proto $proto
remote $MYIP $port
http-proxy $MYIP $PORT_SQUID
http-proxy-option CUSTOM-HEADER X-Forwarded-Host domain.com
resolv-retry infinite
route-method exe
nobind
persist-key
persist-tun
auth-user-pass
comp-lzo
verb 3
<ca>
$(cat /etc/openvpn/server/ca.crt)
</ca>
EOF
    cp -f "/etc/openvpn/${file}.ovpn" "/home/vps/public_html/${file}.ovpn"
}

setup_ohp() {
    if [ ! -x /usr/local/bin/ohp ]; then
        wget -q -O /usr/local/bin/ohp "${SERVER_HOST}/module/ohp" || { echo "[WARN] ohp non telecharge."; return 0; }
        chmod +x /usr/local/bin/ohp
    fi
    cat > /etc/systemd/system/ohp.service <<EOF
[Unit]
Description=OHP Proxy
Wants=network.target
After=network.target
[Service]
ExecStart=/usr/local/bin/ohp -port $PORT_OHP -proxy 127.0.0.1:$PORT_SQUID -tunnel 127.0.0.1:$PORT_OVPN_TCP
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable ohp >/dev/null 2>&1 || true
    systemctl restart ohp >/dev/null 2>&1 || true
}

setup_iptables() {
    [ -n "$DTC" ] || return 0
    local net
    for net in 10.6.0.0/24 10.7.0.0/24; do
        iptables -t nat -C POSTROUTING -s "$net" -o "$DTC" -j MASQUERADE 2>/dev/null || \
            iptables -t nat -I POSTROUTING -s "$net" -o "$DTC" -j MASQUERADE 2>/dev/null || true
    done
    iptables-save > /etc/iptables.up.rules 2>/dev/null || true
    command -v netfilter-persistent >/dev/null 2>&1 && netfilter-persistent save >/dev/null 2>&1 || true
}

finalize() {
    if systemctl list-unit-files 2>/dev/null | grep -q '^openvpn-server@'; then
        systemctl restart 'openvpn-server@server-tcp-1194' >/dev/null 2>&1 || true
        systemctl restart 'openvpn-server@server-udp-2200' >/dev/null 2>&1 || true
    elif systemctl list-unit-files 2>/dev/null | grep -q '^openvpn.service'; then
        systemctl restart openvpn >/dev/null 2>&1 || true
    fi
}

install_packages || { echo "[ERROR] Paquets OpenVPN/Squid indisponibles."; exit 1; }
config_squid
setup_openvpn
make_client_conf client-tcp-1194 tcp "$PORT_OVPN_TCP"
make_client_conf client-udp-2200 udp "$PORT_OVPN_UDP"
make_client_conf client-tcp-ssl tcp "$PORT_OVPN_TCP"
setup_ohp
setup_iptables
finalize
echo "[*] OpenVPN / Squid / OHP installes."
