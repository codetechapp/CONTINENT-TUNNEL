#!/bin/bash
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
export SERVER_HOST
clear
export LN='\e[38;5;39m'
export BG='\e[48;5;24m'
export NC='\e[0m'
export GR='\e[32m'
export RD='\e[31m'
export Nameserver=$(cat /etc/slowdns/nsdomain)
echo "Please Wait ... Installing required packages"
REQUIRED_PACKAGES=(
curl wget dnsutils git screen whois pwgen python jq fail2ban sudo
gnutls-bin mlocate dh-make libaudit-dev build-essential dos2unix debconf-utils
)
for package in "${REQUIRED_PACKAGES[@]}"; do
if ! dpkg-query -W --showformat='${Status}\n' "$package" | grep -q "install ok installed"; then
apt-get -qq install "$package" -y &>/dev/null
fi
done
clear
echo "Installing Go (golang)..."
rm -fr /usr/bin/go
wget -q -O go1.22.0.linux-amd64.tar.gz "${SERVER_HOST}/module/external/go/go1.22.0.linux-amd64.tar.gz" || { echo "[ERROR] Failed to download Go"; exit 1; }
wget -q -O go1.22.0.linux-amd64.tar.gz.sha256 "${SERVER_HOST}/module/external/go/go1.22.0.linux-amd64.tar.gz.sha256" || { echo "[ERROR] Failed to download Go checksum"; exit 1; }
[ "$(awk '{print $1}' go1.22.0.linux-amd64.tar.gz.sha256)" = "$(sha256sum go1.22.0.linux-amd64.tar.gz | awk '{print $1}')" ] || { echo "[ERROR] Go checksum mismatch"; exit 1; }
sudo tar -C /usr/local -xzf go1.22.0.linux-amd64.tar.gz
rm -f go1.22.0.linux-amd64.tar.gz go1.22.0.linux-amd64.tar.gz.sha256
grep -q '/usr/local/go/bin' /root/.bashrc || echo 'export PATH="/usr/local/go/bin:$PATH"' >> /root/.bashrc
cd ~ || exit
source .bashrc
go version
install_slowdns() {
cd /root || exit
rm -rf /etc/slowdns
git clone https://www.bamsoftware.com/git/dnstt.git
cd dnstt/dnstt-server || exit
rm -f go.sum
go mod tidy
go build
mkdir -p /etc/slowdns
mv dnstt-server /etc/slowdns/dns-server
chmod +x /etc/slowdns/dns-server
/etc/slowdns/dns-server -gen-key \
-privkey-file /etc/slowdns/server.key \
-pubkey-file /etc/slowdns/server.pub
clear
systemctl stop dnstt 2>/dev/null || true
pkill dns-server 2>/dev/null || true
rm -f /etc/systemd/system/dnstt.service
cat >/etc/systemd/system/dnstt.service <<END
[Unit]
Description=SlowDNS Service
Documentation=https://google.com
After=network.target nss-lookup.target
[Service]
Type=simple
User=root
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ExecStart=/etc/slowdns/dns-server -udp :5300 -privkey-file /etc/slowdns/server.key $Nameserver 127.0.0.1:22
Restart=on-failure
[Install]
WantedBy=multi-user.target
END
systemctl daemon-reload
systemctl enable dnstt
systemctl start dnstt
sed -i 's/#AllowTcpForwarding yes/AllowTcpForwarding yes/' /etc/ssh/sshd_config
systemctl restart ssh
}
install_firewall() {
local interface
interface=$(ip route get 8.8.8.8 | awk '/dev/ {print $5}')
iptables -I INPUT -p udp --dport 5300 -j ACCEPT &>/dev/null
iptables -t nat -I PREROUTING -i "$interface" -p udp --dport 53 -j REDIRECT --to-ports 5300
iptables-save >/etc/iptables.up.rules
iptables-restore < /etc/iptables.up.rules
netfilter-persistent save
netfilter-persistent reload
}
install_slowdns
install_firewall
echo ""
rm -rf /root/go /root/dnstt
echo -e "${LN}●━━━━━━━━━━━━━━━━━ 🜲 CONTINENT TUNNEL ━━━━━━━━━━━━━━━━━●${NC}"
echo " SlowDNS Autoscript installation completed!"
echo -e "${LN}●━━━━━━━━━━━━━━━━━ 🜲 CONTINENT TUNNEL ━━━━━━━━━━━━━━━━━●${NC}"


