#!/bin/bash
clear
export DEBIAN_FRONTEND=noninteractive
: "${LOCAL_DIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
local_install() {
local rel="$1" dest="$2"
local src="${LOCAL_DIR}/${rel}"
if [[ -f "$src" ]]; then
cp -f "$src" "$dest"
return 0
else
echo "[WARN] Fichier local absent : ${rel} (ignoré)"
return 1
fi
}
setup_variables() {
MYIP=$(cat /etc/ct/ipv4 2>/dev/null); [[ "$MYIP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || MYIP=$(curl -4 -s --max-time 5 ifconfig.me 2>/dev/null)
NET=$(ip -o -4 route show to default | awk '{print $5}')
source /etc/os-release
ver=$VERSION_ID
}
set_simple_password() {
# REMOVED (security): this used to overwrite /etc/pam.d/common-password with a
# file decrypted using a passphrase hardcoded in this repository. Secrets never
# live in the repo, and weakening the system password policy is not required
# for the documented SSH flow (sshd PasswordAuthentication drop-in is enough).
echo "[INFO] PAM password policy left untouched (no hardcoded secrets)."
}
setup_rc_local() {
cat > /etc/systemd/system/rc-local.service <<-END
[Unit]
Description=/etc/rc.local
ConditionPathExists=/etc/rc.local
[Service]
Type=forking
ExecStart=/etc/rc.local start
TimeoutSec=0
StandardOutput=tty
RemainAfterExit=yes
SysVStartPriority=99
[Install]
WantedBy=multi-user.target
END
cat > /etc/rc.local <<-END
exit 0
END
chmod +x /etc/rc.local
systemctl daemon-reload
systemctl enable rc-local
systemctl start rc-local
}
# nginx setup removed from here on purpose: xray.sh is the single owner
# of nginx.conf (it runs after the TLS certificate exists). Having this
# script *also* write nginx.conf and start nginx earlier — before
# /etc/xray/xray.crt and .key exist — made nginx fail to start (missing
# cert files) and enabled a service that stayed in a failed state.
prepare_nginx_package() {
apt-get install -y nginx
rm -f /etc/nginx/sites-enabled/default /etc/nginx/sites-available/default /etc/nginx/conf.d/default.conf
mkdir -p /etc/systemd/system/nginx.service.d
printf "[Service]\nExecStartPost=/bin/sleep 0.1\n" > /etc/systemd/system/nginx.service.d/override.conf
systemctl daemon-reload
}
setup_web_directories() {
mkdir -p /home/vps/public_html
local_install "module/index" "/home/vps/public_html/index.html"
local_install "module/error.html" "/home/vps/public_html/error.html"
chown -R www-data:www-data /home/vps/public_html
}
install_badvpn() {
# The badvpn-udpgw binary and its "newudpgw" download only ever existed on
# the deleted repo and were never bundled in this package - skip cleanly
# instead of installing a broken/empty binary and enabling a dead service.
if [[ -f "${LOCAL_DIR}/module/newudpgw" ]] && local_install "module/badvpn@.service" "/etc/systemd/system/badvpn@.service"; then
local_install "module/newudpgw" "/usr/bin/badvpn-udpgw"
chmod +x /usr/bin/badvpn-udpgw
systemctl daemon-reload
systemctl enable --now badvpn@7100
systemctl enable --now badvpn@7200
systemctl enable --now badvpn@7300
echo "BadVPN installed and started on ports 7100-7300."
else
echo "[WARN] module/newudpgw (binaire) et/ou module/badvpn@.service absents du package local - BadVPN non installé."
fi
}
configure_ssh_dropbear() {
apt-get update -y
apt-get install -y dropbear
grep -q "^PasswordAuthentication yes" /etc/ssh/sshd_config || \
sed -i 's/^PasswordAuthentication.*/PasswordAuthentication yes/' /etc/ssh/sshd_config
# Standard scheme only: OpenSSH direct on 22. Exotic ports (500/40000/81/51443/58080/666) removed.
systemctl restart ssh
# Dropbear: internal backend ONLY (8888, reachable via nginx /ssh on 80 payload / 443 WSS).
cat > /etc/default/dropbear << END
NO_START=0
# Internal backend ONLY: dropbear listens on 127.0.0.1:8888 (address:port form
# of -p). External clients reach it through nginx on 80 (payload) / 443 (WSS)
# via ws-dropbear — never directly on 8888. The admin SSH stays on port 22.
DROPBEAR_PORT="127.0.0.1:8888"
DROPBEAR_EXTRA_ARGS=""
DROPBEAR_BANNER="/etc/issue.net"
DROPBEAR_RECEIVE_WINDOW=65536
END
grep -q "/bin/false" /etc/shells || echo "/bin/false" >> /etc/shells
grep -q "/usr/sbin/nologin" /etc/shells || echo "/usr/sbin/nologin" >> /etc/shells
systemctl enable dropbear
systemctl restart dropbear
}
configure_stunnel() {
STUNNEL_VERSION="5.77"
# stunnel-5.77.tar.gz was only ever mirrored on a now-removed external
# repo and isn't bundled in this package. stunnel itself is public open
# source software (not "ppstech" content), so fall back to the official
# upstream tarball instead of a dead link.
LOCAL_STUNNEL_TGZ="${LOCAL_DIR}/core/stunnel-${STUNNEL_VERSION}.tar.gz"
STUNNEL_URL="https://www.stunnel.org/downloads/stunnel-${STUNNEL_VERSION}.tar.gz"
INSTALL_DIR="/usr/local/bin"
ETC_DIR="/etc/stunnel5"
CONF_FILE="$ETC_DIR/stunnel5.conf"
PEM_FILE="$ETC_DIR/stunnel5.pem"
SYSTEMD_UNIT="/etc/systemd/system/stunnel5.service"
echo "[*] Installing dependencies ..."
apt update -y
apt install -y build-essential libssl-dev libwrap0-dev zlib1g-dev unzip wget
echo "[*] Installing stunnel5 ..."
cd /root
rm -rf "stunnel-${STUNNEL_VERSION}" "stunnel-${STUNNEL_VERSION}.tar.gz"
if [[ -f "$LOCAL_STUNNEL_TGZ" ]]; then
cp -f "$LOCAL_STUNNEL_TGZ" "stunnel-${STUNNEL_VERSION}.tar.gz"
else
echo "[INFO] Source stunnel absente du package local, téléchargement depuis stunnel.org..."
wget -q -O "stunnel-${STUNNEL_VERSION}.tar.gz" "$STUNNEL_URL"
fi
if [[ ! -s "stunnel-${STUNNEL_VERSION}.tar.gz" ]]; then
echo "[WARN] Could not fetch the stunnel source, configure_stunnel aborted."
return 1
fi
tar xzf "stunnel-${STUNNEL_VERSION}.tar.gz"
cd "stunnel-${STUNNEL_VERSION}"
./configure --prefix=/usr/local
make -j$(nproc)
make install
cp /usr/local/bin/stunnel "$INSTALL_DIR/stunnel5"
chmod 755 "$INSTALL_DIR/stunnel5"
echo "[*] Setting up certificates ..."
rm -rf "$ETC_DIR"
mkdir -p "$ETC_DIR"
if [[ -f /etc/xray/xray.crt && -f /etc/xray/xray.key ]]; then
echo "[*] Found existing Xray certs, using them."
cat /etc/xray/xray.key /etc/xray/xray.crt > "$PEM_FILE"
else
echo "[*] No certs found, generating self-signed certificate ..."
openssl req -new -x509 -days 1095 -nodes \
-subj "/C=MY/ST=Selangor/L=ShahAlam/O=ppstech/OU=stunnel/CN=$(hostname -f)/emailAddress=admin@localhost" \
-out "$ETC_DIR/stunnel.crt" -keyout "$ETC_DIR/stunnel.key"
cat "$ETC_DIR/stunnel.key" "$ETC_DIR/stunnel.crt" > "$PEM_FILE"
fi
chmod 600 "$PEM_FILE"
echo "[*] Writing stunnel5.conf ..."
cat > "$CONF_FILE" <<-EOF
cert = $PEM_FILE
client = no
foreground = yes
socket = a:SO_REUSEADDR=1
socket = l:TCP_NODELAY=1
socket = r:TCP_NODELAY=1
[dropbear-447]
accept = 447
connect = 127.0.0.1:8888
[openssh-777]
accept = 777
connect = 127.0.0.1:22
[openvpn-442]
accept = 442
connect = 127.0.0.1:1194
EOF
echo "[*] Creating systemd service ..."
cat > "$SYSTEMD_UNIT" <<-EOF
[Unit]
Description=Stunnel5 Service
Documentation=https://stunnel.org
After=network.target
[Service]
ExecStart=$INSTALL_DIR/stunnel5 $CONF_FILE
Restart=on-failure
[Install]
WantedBy=multi-user.target
EOF
echo "[*] Enabling and starting stunnel5 ..."
systemctl daemon-reload
systemctl enable stunnel5
systemctl restart stunnel5
rm -rf /root/stunnel-5.77
rm /root/stunnel-5.77.tar.gz
}
install_ddos_deflate() {
apt-get install -y cron
if [ -d '/usr/local/ddos' ]; then
echo "Please uninstall previous version first"
return
fi
mkdir -p /usr/local/ddos
wget -q -O /usr/local/ddos/ddos.conf http://www.inetbase.com/scripts/ddos/ddos.conf
wget -q -O /usr/local/ddos/LICENSE http://www.inetbase.com/scripts/ddos/LICENSE
wget -q -O /usr/local/ddos/ignore.ip.list http://www.inetbase.com/scripts/ddos/ignore.ip.list
wget -q -O /usr/local/ddos/ddos.sh http://www.inetbase.com/scripts/ddos/ddos.sh
chmod 0755 /usr/local/ddos/ddos.sh
ln -sf /usr/local/ddos/ddos.sh /usr/local/sbin/ddos
/usr/local/ddos/ddos.sh --cron > /dev/null 2>&1
}
setup_firewall() {
apt-get install -y iptables-persistent
for t in "get_peers" "announce_peer" "find_node" "BitTorrent" "BitTorrent protocol" "peer_id=" ".torrent" "announce.php?passkey=" "torrent" "announce" "info_hash"; do
iptables -A FORWARD -m string --string "$t" --algo bm -j DROP
done
iptables-save > /etc/iptables.up.rules
iptables-restore -t < /etc/iptables.up.rules
netfilter-persistent save
netfilter-persistent reload
}
setup_cronjobs() {
cat > /etc/cron.d/re_otm <<-END
SHELL=/bin/sh
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
0 2 * * * root /sbin/reboot
END
cat > /etc/cron.d/xp_otm <<-END
SHELL=/bin/sh
PATH=/usr/local/sbin:/usr/local/bin:/sbin:/bin:/usr/sbin:/usr/bin
0 0 * * * root /usr/bin/xp
END
echo "7" > /home/re_otm
systemctl restart cron
}
cleanup_system() {
apt-get autoclean -y >/dev/null 2>&1
apt-get -y --purge remove samba* apache2* bind9* sendmail* >/dev/null 2>&1 || true
apt-get autoremove -y >/dev/null 2>&1
history -c
echo "unset HISTFILE" >> /etc/profile
rm -f /root/*.pem /root/ssh.sh /root/bbr.sh
}
restart_services() {
systemctl restart ssh || true
systemctl restart dropbear || true
systemctl restart fail2ban || true
systemctl restart vnstat || true
}
update_banner() {
local_install "module/issue.net" "/etc/issue.net"
grep -q "Banner /etc/issue.net" /etc/ssh/sshd_config || \
echo "Banner /etc/issue.net" >> /etc/ssh/sshd_config
sed -i 's@DROPBEAR_BANNER=""@DROPBEAR_BANNER="/etc/issue.net"@g' /etc/default/dropbear
}
install_depsws() {
echo "[INFO] Installing dependencies..."
apt-get update -y
apt-get install -y wget curl python3
}
install_ws_scripts() {
# Real, persistent WebSocket layer in front of Dropbear (internal 8888).
# Two independent forwarders, each backed by an actual systemd unit
# (Restart=on-failure), replacing the old tmux-based setup which died
# on every reboot and the previous ws.py/ws-com path whose service
# files were never bundled.
#
#  - dropbear-ws.py -> /usr/local/bin/ws-dropbear, listens on 127.0.0.1:8880,
#    forwards to 127.0.0.1:8888 (dropbear). Reached via nginx:
#    port 80  → location /ssh (SSH Payload, plain WS)
#    port 443 → location /ssh (SSH WebSocket over TLS)
#  - ws-stunnel      -> /usr/local/bin/ws-stunnel, listens on 700,
#    forwards to 127.0.0.1:69 (secondary/OpenVPN path).
local_install "module/dropbear-ws.py" "/usr/local/bin/ws-dropbear"
chmod +x /usr/local/bin/ws-dropbear
local_install "module/service-wsdropbear" "/etc/systemd/system/ws-dropbear.service"

local_install "module/ws-stunnel" "/usr/local/bin/ws-stunnel"
chmod +x /usr/local/bin/ws-stunnel
local_install "module/ws-stunnel.service" "/etc/systemd/system/ws-stunnel.service"
}
enable_start_ws_services() {
echo "[INFO] Enabling and starting WebSocket services..."
systemctl daemon-reload
for service in ws-dropbear ws-stunnel; do
if [[ -f "/etc/systemd/system/${service}.service" ]]; then
systemctl enable "${service}.service" >/dev/null 2>&1
systemctl restart "${service}.service"
if systemctl is-active --quiet "${service}.service"; then
echo "[OK] ${service}.service actif."
else
echo "[WARN] ${service}.service n'a pas démarré, vérifier: journalctl -u ${service}"
fi
else
echo "[WARN] ${service}.service non installé, ignoré."
fi
done
}
mainws() {
install_depsws
install_ws_scripts
enable_start_ws_services
echo ""
echo "[*] SSH WebSocket Installed Successfully☑️!"
echo "[*] Loading..."
sleep 3
clear
}
main() {
setup_variables
set_simple_password
setup_rc_local
prepare_nginx_package
setup_web_directories
install_badvpn
configure_ssh_dropbear
configure_stunnel
install_ddos_deflate
setup_firewall
setup_cronjobs
cleanup_system
update_banner
restart_services
echo ""
echo "[*] SSH Tunnel Installed Successfully☑️.."
echo "[*] loading...."
echo ""
sleep 5
clear
mainws
}
main
