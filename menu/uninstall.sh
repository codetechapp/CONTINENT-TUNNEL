#!/bin/bash
clear
export LN='\e[34m'
export BG='\e[44m'
export NC='\e[0m'
export GR='\e[32m'
export RD='\e[31m'

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}        🜲 CONTINENT TUNNEL UNINSTALLER 🜲        ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${RD}⚠️  WARNING: This will remove ALL components!${NC}"
echo -e "${LN}┃${NC} ${RD}   Are you sure you want to continue? (yes/y)${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━ 🜲 PPS_TECH ━━━━━━━━━━━━━━━━━━━●${NC}"
echo ""
read -p "  Your choice: " confirm
confirm=$(echo "$confirm" | tr '[:upper:]' '[:lower:]')

if [[ "$confirm" != "yes" && "$confirm" != "y" ]]; then
    echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
    echo -e "${LN}┃${NC} ${GR}Uninstall cancelled.${NC}"
    echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
    exit 0
fi

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Stopping services...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
for svc in ppsbot xray nginx dropbear stunnel5 runn squid openvpn ohp zivpn dnstt udp-custom \
           ws-dropbear ws-stunnel sshws sshwsssl hysteria2-server tuic-server wg-quick@wg0 \
           ct-webpanel \
           badvpn@7100 badvpn@7200 badvpn@7300; do
    systemctl stop "$svc" 2>/dev/null
    systemctl disable "$svc" 2>/dev/null
done
rm -f /etc/systemd/system/ws-dropbear.service /etc/systemd/system/ws-stunnel.service \
      /etc/systemd/system/sshws.service /etc/systemd/system/sshwsssl.service \
      /etc/systemd/system/badvpn@.service
systemctl daemon-reload

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing menu commands...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
for script in dns zivpn expiry domain iptools menu socks ssh status trojan vless vmess netguard port log pps_bot_panel update uninstall webpanel webpanel-users; do
    rm -f "/usr/local/sbin/${script}"
done
rm -f /usr/local/sbin/ct-webpanel-sync /usr/local/sbin/ct-webpanel-setport /usr/local/sbin/ct-webpanel-resetport
sed -i '\|/usr/local/sbin/ct-webpanel-sync|d' /etc/crontab 2>/dev/null

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing Telegram bot...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
rm -rf /etc/pps_bot

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing configuration files...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
rm -rf /etc/xray /etc/slowdns /etc/stunnel5 /root/.acme.sh /etc/ct /etc/hysteria /etc/tuic /opt/ct-webpanel /etc/udp-custom
rm -f /etc/systemd/system/ct-webpanel.service /etc/systemd/system/udp-custom.service
rm -f /etc/nginx/ct-webpanel-proxy.conf
sed -i '\|ct-webpanel-proxy.conf|d' /etc/nginx/nginx.conf 2>/dev/null

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Restoring Dropbear to a clean default state...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
sed -i 's/^DROPBEAR_EXTRA_ARGS=.*/DROPBEAR_EXTRA_ARGS=""/' /etc/default/dropbear 2>/dev/null
sed -i 's/^DROPBEAR_PORT=.*/DROPBEAR_PORT=22/' /etc/default/dropbear 2>/dev/null

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Restoring IPv6 (was disabled by the installer)...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
rm -f /etc/sysctl.d/98-continent-tunnel-noipv6.conf
sysctl -w net.ipv6.conf.all.disable_ipv6=0 >/dev/null 2>&1
sysctl -w net.ipv6.conf.default.disable_ipv6=0 >/dev/null 2>&1
if [ -f /etc/default/grub ] && grep -q "ipv6.disable=1" /etc/default/grub; then
sed -i 's/ipv6.disable=1 //; s/ipv6.disable=1//' /etc/default/grub
command -v update-grub >/dev/null 2>&1 && update-grub >/dev/null 2>&1
fi

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing scheduled tasks (cron)...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
sed -i '/shutdown -r now/d; /\/usr\/local\/sbin\/log/d; /\/usr\/local\/sbin\/expiry/d' /etc/crontab

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing welcome banner...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
rm -rf /usr/local/lib/continent /etc/profile.d/continent-banner.sh

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing installed packages...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
apt-get remove --purge -y nginx dropbear stunnel5 fail2ban 2>/dev/null

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Cleaning up...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
rm -f /root/*.sh /root/*.pem /root/domain /root/nsdomain /etc/version /etc/xray/port_info
rm -f /root/.profile

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Restoring PATH...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
sed -i '/export PATH=\/usr\/local\/sbin/d' /root/.bashrc

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing user accounts...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
for user in $(awk -F: '$3>=1000 && $1!="nobody" && $7=="/bin/false" {print $1}' /etc/passwd); do
    userdel -r "$user" 2>/dev/null
done

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing Hysteria2 / TUIC / WireGuard...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
bash <(curl -fsSL https://get.hy2.sh/) --remove >/dev/null 2>&1
rm -f /usr/local/bin/tuic-server
command -v wg-quick >/dev/null 2>&1 && wg-quick down wg0 2>/dev/null
rm -rf /etc/wireguard

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[*] Removing badvpn...${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
rm -f /usr/bin/badvpn-udpgw

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}            🜲 UNINSTALL COMPLETE ✅ 🜲            ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲PPS_TECH━━━━━━━━━━━━━━━━━━━━●${NC}"
echo ""
echo -e "${GR}System will reboot in 5 seconds.${NC}"
sleep 5
reboot