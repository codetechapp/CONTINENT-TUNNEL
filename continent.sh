 #!/bin/bash
clear
export LN='\e[38;5;39m'
export BG='\e[48;5;24m'
export NC='\e[0m'
export GR='\e[32m'
export RD='\e[31m'

export MYIP=$(curl -s ifconfig.me 2>/dev/null || wget -qO- ipv4.icanhazip.com 2>/dev/null || ip -4 addr show eth0 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | head -1)

# ---- Dépôt officiel : seule définition du lien dans le projet ----
readonly REPO_HOST="github.com"
readonly REPO_USER="codetechapp"
readonly REPO_NAME="CONTINENT-TUNNEL"
readonly REPO_BRANCH="main"
readonly SERVER_HOST="https://raw.githubusercontent.com/${REPO_USER}/${REPO_NAME}/${REPO_BRANCH}"
readonly TIMEZONE="Asia/Kuala_Lumpur"

install_repo_config() {
mkdir -p /etc/continent
cat > /etc/continent/repo.conf <<EOF
REPO_HOST=${REPO_HOST}
REPO_USER=${REPO_USER}
REPO_NAME=${REPO_NAME}
REPO_BRANCH=${REPO_BRANCH}
SERVER_HOST="https://raw.githubusercontent.com/\${REPO_USER}/\${REPO_NAME}/\${REPO_BRANCH}"
EOF
chmod 644 /etc/continent/repo.conf
}

check_os() {
if [ -f /etc/os-release ]; then
. /etc/os-release
if [[ "$ID" == "ubuntu" || "$ID" == "debian" ]]; then
return 0
else
echo "Unsupported OS: $ID. Exiting."
exit 1
fi
else
echo "Cannot detect OS. Exiting."
exit 1
fi
}

check_root_virt() {
[ "$EUID" -ne 0 ] && { echo "Run as root"; exit 1; }
[ "$(systemd-detect-virt)" = "openvz" ] && { echo "OpenVZ is not supported"; exit 1; }
}

setup_host_time() {
local localip hst host_entry
localip=$(hostname -I | awk '{print $1}')
hst=$(hostname)
host_entry=$(awk '{print $2}' /etc/hosts | grep -w "$hst" || true)
[ "$hst" != "$host_entry" ] && echo "$localip $hst" >> /etc/hosts
ln -fs "/usr/share/zoneinfo/$TIMEZONE" /etc/localtime
sysctl -w net.ipv6.conf.all.disable_ipv6=1 >/dev/null 2>&1
sysctl -w net.ipv6.conf.default.disable_ipv6=1 >/dev/null 2>&1
}

prepare_env() {
mkdir -p /etc/xray
mkdir -p /etc/slowdns
touch /etc/xray/domain
touch /etc/slowdns/nsdomain
}

function show_tns() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG} 🜲 CONTINENT TUNNEL 🜲 TERMS & CONDITIONS PANEL ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}Welcome to CONTINENT TUNNEL Services!${NC}"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} [*] Please read the terms below carefully"
echo -e "${LN}┃${NC} [*] CONTINENT TUNNEL is provided as-is, no warranties."
echo -e "${LN}┃${NC} [*] Do not use this service for illegal activities."
echo -e "${LN}┃${NC} [*] CONTINENT TUNNEL is not liable for data loss or leaks."
echo -e "${LN}┃${NC} [*] You must follow all applicable laws."
echo -e "${LN}┃${NC} [*] You must not using TORRENT and making Hacking"
echo -e "${LN}┃${NC} [*] Terms may change anytime without notice."
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━●${NC}"
echo -e "${LN}┃${NC} [01] • Accept Terms"
echo -e "${LN}┃${NC} [02] • Decline & Exit"
echo -e "${LN}┃${NC}  by 🜲 CONTINENT TEAM 🜲 ☑️"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━●${NC}"
echo
read -p "  Select an option : " opt
echo ""
case $opt in
1 | 01)
clear
echo -e " ${GR}You have accepted☑️ the Terms & Conditions.${NC}"
echo -e " ${GR}Loading...${NC}"
sleep 5
add_domain
;;
2 | 02)
clear
echo -e " ${RD}You declined❌ the Terms & Conditions.${NC}"
echo -e " ${RD}Exiting...${NC}"
# personal /root/*.sh files are never deleted
sleep 10
exit 0
;;
*)
echo -e "${RD} [ERROR] Invalid selection!${NC}"
# personal /root/*.sh files are never deleted
sleep 10
exit 0
;;
esac
}

function add_domain() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                 DOMAIN PANEL                   ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo
while true; do
read -rp " Hostname / Domain: " host
if [[ -z "$host" ]]; then
echo -e " ${RD}Domain cannot be empty. Please try again.${NC}"
continue
fi
domain_ip=$(getent ahosts "$host" | awk '{print $1; exit}')
if [[ "$domain_ip" == "$MYIP" ]]; then
break
else
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                 DOMAIN PANEL                   ${NC} ${LN} ┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${RD}✘ Domain does not point to this VPS!${NC}"
echo -e "${LN}┃${NC} ${RD}Domain resolves to: $domain_ip${NC}"
echo -e "${LN}┃${NC} ${RD}VPS public IP is : $MYIP${NC}"
echo -e "${LN}┃${NC} ${RD}Please fix your DNS settings and try again.${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
echo ""
read -n 1 -s -r -p " Press any key to return to the menu..."
add_domain
return
fi
done
echo "$host" > /root/domain
echo "$host" > /etc/xray/domain
echo

mkdir -p /etc/slowdns
while true; do
    read -rp " NS Domain : " Nameserver
    if [[ -z "$Nameserver" ]]; then
        echo -e "${RD}NS Domain cannot be empty. Please enter a value.${NC}"
    else
        echo "$Nameserver" > /etc/slowdns/nsdomain
        echo "$Nameserver" > /root/nsdomain
        if [[ -f /etc/slowdns/nsdomain && -s /etc/slowdns/nsdomain ]]; then
            echo -e "${GR}☑️ NS Domain saved: $Nameserver${NC}"
            break
        else
            echo -e "${RD}❌ Failed to write NS Domain. Retry.${NC}"
        fi
    fi
done

if [[ -f /root/domain ]]; then
domain=$(cat /root/domain)
elif [[ -f /etc/xray/domain ]]; then
domain=$(cat /etc/xray/domain)
else
echo -e "${RD} [*] Domain file not found!${NC}"
# personal /root/*.sh files are never deleted
exit 1
fi
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                 DOMAIN PANEL                   ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} Domain has been set successfully!"
echo -e "${LN}┃${NC} Main Domain: ${domain}"
echo -e "${LN}┃${NC} NS Domain: $Nameserver"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} AutoScript by 🜲 CONTINENT TEAM 🜲"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
sleep 4
echo " [*] Installation started...."
sleep 3
}

update_system() {
echo "[INFO] Updating system..."
apt-get update -y
apt-get upgrade -y
apt-get dist-upgrade -y
apt-get remove --purge -y ufw firewalld exim4 nginx* dropbear* apache2*
apt autoremove -y
}

install_packages() {
echo "[INFO] Installing packages..."
apt-get install -y \
screen curl jq bzip2 gzip vnstat coreutils rsyslog iftop zip unzip git \
apt-transport-https build-essential wget figlet ruby-full python3 python3-pip make cmake \
net-tools nano sed gnupg gnupg1 bc shc libxml-parser-perl neofetch lsof \
libsqlite3-dev libz-dev gcc g++ libreadline-dev zlib1g-dev libssl-dev \
dropbear fail2ban nginx certbot iptables-persistent
if command -v gem >/dev/null; then
gem install lolcat >/dev/null
fi
if ! dpkg -s nginx >/dev/null 2>&1; then
echo "[ERROR] nginx failed to install"
exit 1
fi
}

run_scripts() {
scripts=("sshws.sh" "xray.sh" "vpn.sh" "websocket.sh" "setup_zivpn.sh" "setup_dns.sh" "setup_udp.sh" "validator.sh")
for script in "${scripts[@]}"; do
url="${SERVER_HOST}/core/${script}"
echo "[INFO] Downloading $script..."
if wget -q "$url" -O "$script"; then
chmod +x "$script"
echo "[INFO] Running $script..."
./"$script"
else
echo "[ERROR] Failed to download $script from $url"
fi
done
[ -f /root/nsdomain ] && cp /root/nsdomain /etc/slowdns/nsdomain
}

install_menu() {
for script in dns zivpn expiry domain iptools menu socks ssh status trojan vless vmess netguard port log continent_bot_panel rollback update; do
wget -q -O "/usr/local/sbin/${script}" "${SERVER_HOST}/menu/${script}.sh"
chmod +x "/usr/local/sbin/$script"
done
}

install_continent_bot() {
echo "[INFO] Installing CONTINENT TUNNEL Telegram Bot dependencies..."
apt-get install -y python3 python3-pip -qq
pip3 install pyTelegramBotAPI -q
mkdir -p /etc/continent_bot
mkdir -p /etc/continent_bot/modules
wget -q "${SERVER_HOST}/menu/continentbot.py" -O /etc/continent_bot/continentbot.py
chmod +x /etc/continent_bot/continentbot.py
echo "[INFO] CONTINENT TUNNEL Bot dependencies installed successfully."
}

install_modules() {
echo "[INFO] Installing Python modules for Telegram Bot..."
mkdir -p /etc/continent_bot/modules
for module in __init__ system_core ssh_core admin_core xray_core zivpn_core; do
wget -q -O "/etc/continent_bot/modules/${module}.py" "${SERVER_HOST}/module/${module}.py"
chmod +x "/etc/continent_bot/modules/${module}.py"
done
echo "[INFO] Python modules installed successfully."
}

install_uninstaller() {
    wget -q -O "/usr/local/sbin/uninstall" "${SERVER_HOST}/menu/uninstall.sh"
    chmod +x "/usr/local/sbin/uninstall"
}

setup_autoreboot() {
grep -q "shutdown -r now" /etc/crontab || \
echo "0 0 * * * root /sbin/shutdown -r now" >> /etc/crontab
}

setup_autolog() {
grep -q "/usr/local/sbin/log" /etc/crontab || \
echo "*/30 * * * * root /usr/local/sbin/log" >> /etc/crontab
}

setup_autoexp() {
local cronjob="55 23 * * * root /usr/local/sbin/expiry"
grep -q "/usr/local/sbin/expiry" /etc/crontab || echo "$cronjob" >> /etc/crontab
}

setup_profile() {
grep -q '/usr/local/sbin' /root/.bashrc || \
echo 'export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin' >> /root/.bashrc
cat > /root/.profile <<'EOF'
if [ -f ~/.bashrc ]; then
. ~/.bashrc
fi
clear
menu
EOF
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
echo "[*] Profile configured"
}

cleanner() {
:
}

restart_services() {
echo "[*] Enabling and restarting all system services..."
SERVICES=(
ssh dropbear stunnel5 cron nginx vnstat fail2ban
proxy xray runn squid openvpn ohp zivpn dnstt udp-custom
)
for svc in "${SERVICES[@]}"; do
if systemctl list-unit-files | grep -q "^$svc.service"; then
echo "[INFO] Restarting $svc..."
systemctl enable "$svc" --now || echo "[WARN] Failed to enable $svc"
systemctl restart "$svc" || echo "[WARN] Failed to restart $svc"
fi
done
for port in 7100 7200 7300; do
svc="badvpn@$port"
if systemctl list-unit-files | grep -q "^$svc.service"; then
echo "[INFO] Restarting $svc..."
systemctl enable "$svc" --now || echo "[WARN] Failed to enable $svc"
systemctl restart "$svc" || echo "[WARN] Failed to restart $svc"
fi
done
echo "[INFO] All services have been enabled and restarted successfully."
}

pps_completed() {
clear
domain=$(cat /etc/xray/domain)
MYIP=$(wget -qO- ipv4.icanhazip.com)
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}           INSTALLATION COMPLETE ☑️              ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}Congratulations! CONTINENT TUNNEL AUTOSCRIPT is ready.${NC}"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} Domain: ${domain}"
echo -e "${LN}┃${NC} VPS IP: ${MYIP}"
echo -e "${LN}┃${NC} Enjoy secure VPN services!"
echo -e "${LN}┃${NC} AutoScript by 🜲 CONTINENT TEAM 🜲"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
echo
}

set_version() {
wget -q "$SERVER_HOST/version" -O /etc/version
wget -q "$SERVER_HOST/port_info" -O /etc/xray/port_info
}

show_port_info() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}              PORT INFORMATION                  ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
if [[ -f /etc/xray/port_info ]]; then
cat /etc/xray/port_info
fi
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
}

enable_bbr() {
sysctl -w net.core.default_qdisc=fq
sysctl -w net.ipv4.tcp_congestion_control=bbr
grep -q "net.core.default_qdisc" /etc/sysctl.conf || echo "net.core.default_qdisc = fq" >> /etc/sysctl.conf
grep -q "net.ipv4.tcp_congestion_control" /etc/sysctl.conf || echo "net.ipv4.tcp_congestion_control = bbr" >> /etc/sysctl.conf
sysctl -p
}

install_panel() {
echo "[INFO] Installing CONTINENT TUNNEL web panel..."
mkdir -p /opt/continent_panel/modules
wget -q -O /opt/continent_panel/continentpanel.py "${SERVER_HOST}/menu/continentpanel.py" || { echo "[ERROR] Panel download failed"; return 1; }
for module in __init__ system_core ssh_core admin_core xray_core zivpn_core; do
wget -q -O "/opt/continent_panel/modules/${module}.py" "${SERVER_HOST}/module/${module}.py"
done
CREDS=$(python3 /opt/continent_panel/continentpanel.py --init 2>/dev/null)
if [ -n "$CREDS" ]; then echo "$CREDS" > /opt/continent_panel/credentials.txt; chmod 600 /opt/continent_panel/credentials.txt; fi
chmod 700 /opt/continent_panel
cat > /etc/systemd/system/continentpanel.service << 'EOF'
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
systemctl daemon-reload
systemctl enable --now continentpanel >/dev/null 2>&1
systemctl restart continentpanel >/dev/null 2>&1
if [ -f /opt/continent_panel/credentials.txt ]; then
echo "[INFO] Panel URL: https://$(cat /etc/xray/domain 2>/dev/null)/panel/"
echo "[INFO] Identifiants enregistres dans /opt/continent_panel/credentials.txt"
fi
}

main() {
check_root_virt
check_os
install_repo_config
setup_host_time
prepare_env
update_system
install_packages
show_tns
run_scripts
install_menu
install_continent_bot
install_modules
install_panel
install_uninstaller
setup_profile
setup_autoreboot
setup_autolog
setup_autoexp
enable_bbr
restart_services
set_version
/usr/local/sbin/update
show_port_info
pps_completed
cleanner
echo "🜲 CONTINENT TUNNEL 🜲 has been successfully installed ☑️😼."
echo "Installation finished☑️. Server will auto reboot in 10 seconds."
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
echo "by 🜲 CONTINENT TEAM 🜲 "
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
sleep 10
reboot
}
main


