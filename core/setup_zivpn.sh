#!/bin/bash
clear
RED='\033[31m'
GREEN='\033[32m'
BLUE='\033[34m'
NC='\033[0m'
LN='\e[38;5;39m'
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
export SERVER_HOST
update_system() {
echo -e "${BLUE}Updating server...${NC}"
sudo apt-get update && sudo apt-get upgrade -y
}
stop_service() {
echo -e "${BLUE}Stopping existing ZIVPN service...${NC}"
if systemctl is-active --quiet zivpn.service; then
systemctl stop zivpn.service
fi
}
download_udp_service() {
echo -e "${BLUE}Downloading ZIVPN UDP service...${NC}"
wget -q -O /usr/local/bin/zivpn "${SERVER_HOST}/module/external/zivpn/udp-zivpn-linux-amd64" || { echo "[ERROR] Failed to download zivpn"; exit 1; }
chmod +x /usr/local/bin/zivpn
mkdir -p /etc/zivpn
touch /etc/zivpn/user.txt
wget -q -O /etc/zivpn/config.json "${SERVER_HOST}/module/zvpn.json"
}
generate_certificates() {
echo -e "${BLUE}Generating certificate files...${NC}"
openssl req -new -newkey rsa:4096 -days 365 -nodes -x509 \
-subj "/C=US/ST=California/L=Los Angeles/O=Example Corp/OU=IT Department/CN=zivpn" \
-keyout "/etc/zivpn/zivpn.key" -out "/etc/zivpn/zivpn.crt"
sysctl -w net.core.rmem_max=16777216 &> /dev/null
sysctl -w net.core.wmem_max=16777216 &> /dev/null
}
create_systemd_service() {
echo -e "${BLUE}Creating systemd service...${NC}"
cat <<EOF > /etc/systemd/system/zivpn.service
[Unit]
Description=ZIVPN UDP VPN Server
After=network.target
[Service]
Type=simple
User=root
WorkingDirectory=/etc/zivpn
ExecStart=/usr/local/bin/zivpn server -c /etc/zivpn/config.json
Restart=always
RestartSec=3
Environment=ZIVPN_LOG_LEVEL=info
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
EOF
}
enable_and_start_service() {
echo -e "${BLUE}Enabling and starting ZIVPN service...${NC}"
systemctl daemon-reload
systemctl enable zivpn.service
systemctl start zivpn.service
}
configure_firewall() {
echo -e "${BLUE}Configuring firewall rules...${NC}"
local iface
iface=$(ip -4 route ls | grep default | grep -Po '(?<=dev )(\S+)' | head -1)
iptables -t nat -C PREROUTING -i "$iface" -p udp --dport 5660:5670 -j DNAT --to-destination :5667 2>/dev/null || \niptables -t nat -A PREROUTING -i "$iface" -p udp --dport 5660:5670 -j DNAT --to-destination :5667
}
touchfile() {
touch /etc/zivpn/user.txt
}
cleanup() {
rm -f setup_zivpn.* &> /dev/null
}
main() {
update_system
stop_service
download_udp_service
generate_certificates
create_systemd_service
enable_and_start_service
configure_firewall
touchfile
cleanup
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
echo -e "${GREEN}ZIVPN UDP installed successfully☑️!${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
}
main

