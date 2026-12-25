#!/bin/bash
clear
export LN='\e[34m'
export BG='\e[44m'
export NC='\e[0m'
export GR='\e[32m'
export RD='\e[31m'

# Resolve the VPS public IPv4 once, with several fallbacks and short
# timeouts (a single slow/blocked source used to make this hang or return
# empty, showing "N/A" everywhere downstream). Cached to /etc/ct/ipv4 so
# every menu/status script reads a file instead of hitting the network
# on every single call (faster menu, works even if outbound to these
# lookup services is later blocked).
resolve_ipv4() {
local ip
for src in \
  "curl -4 -s --max-time 5 ifconfig.me" \
  "curl -4 -s --max-time 5 ipv4.icanhazip.com" \
  "curl -4 -s --max-time 5 api.ipify.org" \
  "wget -4 -qO- --timeout=5 ipv4.icanhazip.com"; do
ip=$($src 2>/dev/null | tr -d '[:space:]')
[[ "$ip" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] && { echo "$ip"; return 0; }
done
ip=$(ip -4 addr show scope global 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | head -1)
[[ -n "$ip" ]] && { echo "$ip"; return 0; }
echo ""
return 1
}
mkdir -p /etc/ct
export MYIP="$(resolve_ipv4)"
echo "${MYIP}" > /etc/ct/ipv4

readonly TIMEZONE="Africa/Douala"

# --- Local package resolution -------------------------------------------
# pps.sh now installs core/menu/module files from the local package folder
# (the one you extracted) instead of downloading them from the (deleted)
# packages, XTLS/Xray-install, acme.sh, GoodbyeAds, dnstt, etc.) still
# installs online as before.
export LOCAL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
readonly MISSING_LOG="/root/pps_missing_files.log"
: > "$MISSING_LOG"

# Copies a file from the local package to a destination. Returns 1 and logs
# a warning (without aborting the install) if the file isn't bundled.
local_install() {
local rel="$1" dest="$2"
local src="${LOCAL_DIR}/${rel}"
if [[ -f "$src" ]]; then
cp -f "$src" "$dest"
return 0
else
echo "[WARN] Fichier local absent : ${rel} (ignoré)" | tee -a "$MISSING_LOG"
return 1
fi
}

# shellcheck source=core/ui.sh
[ -f "${LOCAL_DIR}/core/ui.sh" ] && source "${LOCAL_DIR}/core/ui.sh"
# shellcheck source=core/license.sh
[ -f "${LOCAL_DIR}/core/license.sh" ] && source "${LOCAL_DIR}/core/license.sh"

install_banner() {
mkdir -p /usr/local/lib/continent
local_install "module/banner.sh" "/usr/local/lib/continent/banner.sh"
chmod +x /usr/local/lib/continent/banner.sh 2>/dev/null
cat > /etc/profile.d/continent-banner.sh <<'EOF'
#!/bin/bash
[ -f /usr/local/lib/continent/banner.sh ] && bash /usr/local/lib/continent/banner.sh
EOF
chmod +x /etc/profile.d/continent-banner.sh
}

install_core_library() {
# Persistent copy of core/, used by menu options that re-run an installer
# (hysteria2/tuic/wireguard "reinstall") after the original extracted
# folder may be gone. Everything here stays local to this VPS.
mkdir -p /usr/local/lib/continent/core
cp -f "${LOCAL_DIR}"/core/*.sh /usr/local/lib/continent/core/ 2>/dev/null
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
disable_ipv6
}

disable_ipv6() {
# IPv6 is disabled system-wide: it is not used by any protocol in this
# package and previously caused wasted/unreachable addresses to show up
# in the menu. Disabled both live (sysctl -w) and persistently
# (sysctl.d, survives reboot) on all interfaces, not just the default one.
sysctl -w net.ipv6.conf.all.disable_ipv6=1 >/dev/null 2>&1
sysctl -w net.ipv6.conf.default.disable_ipv6=1 >/dev/null 2>&1
sysctl -w net.ipv6.conf.lo.disable_ipv6=1 >/dev/null 2>&1
cat > /etc/sysctl.d/98-continent-tunnel-noipv6.conf <<-EOF
net.ipv6.conf.all.disable_ipv6 = 1
net.ipv6.conf.default.disable_ipv6 = 1
net.ipv6.conf.lo.disable_ipv6 = 1
EOF
sysctl -p /etc/sysctl.d/98-continent-tunnel-noipv6.conf >/dev/null 2>&1
# GRUB flag so IPv6 stays off across a full reboot on kernels/images
# that re-enable it before sysctl.d is applied.
if [ -f /etc/default/grub ] && ! grep -q "ipv6.disable=1" /etc/default/grub; then
sed -i 's/GRUB_CMDLINE_LINUX_DEFAULT="/GRUB_CMDLINE_LINUX_DEFAULT="ipv6.disable=1 /' /etc/default/grub
command -v update-grub >/dev/null 2>&1 && update-grub >/dev/null 2>&1
fi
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
echo -e "${LN}┃${NC} ${BG}      🜲 PPS TECH TERMS & CONDITIONS PANEL       ${NC} ${LN}┃${NC}"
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
echo -e "${LN}┃${NC}  by 🜲 PPS TECH ☑️"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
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
echo -e " ${RD}Removing all /root/*.sh scripts and exiting...${NC}"
rm -f /root/*.sh
sleep 10
exit 0
;;
*)
echo -e "${RD} [ERROR] Invalid selection!${NC}"
rm -f /root/*.sh
sleep 10
exit 0
;;
esac
}

function add_domain() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                  DOMAIN PANEL                  ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo
while true; do
read -rp " Hostname / Domain: " host
if [[ -z "$host" ]]; then
echo -e " ${RD}Domain cannot be empty. Please try again.${NC}"
continue
fi
command -v dig >/dev/null 2>&1 || apt-get install -y dnsutils -qq
domain_ip=""
# getent/local resolver can return stale/cached results, which is the
# "domain is actually fine but the script says it's not" symptom.
# Query external public resolvers directly instead, and retry a few
# times in case DNS propagation just hasn't finished yet.
for attempt in 1 2 3 4 5; do
for resolver in 1.1.1.1 8.8.8.8 9.9.9.9; do
domain_ip=$(dig +short "@${resolver}" "$host" A 2>/dev/null | tail -n1)
[[ "$domain_ip" == "$MYIP" ]] && break 2
done
[[ "$domain_ip" == "$MYIP" ]] && break
[ "$attempt" -lt 5 ] && { echo -e "${LN} [*] DNS pas encore propagé, nouvel essai dans 10s (${attempt}/5)...${NC}"; sleep 10; }
done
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
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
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
rm -f /root/*.sh
exit 1
fi
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                  DOMAIN PANEL                  ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} Domain has been set successfully!"
echo -e "${LN}┃${NC} Main Domain: ${domain}"
echo -e "${LN}┃${NC} NS Domain: $Nameserver"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} AutoScript by 🜲 PPS TECH 🜲"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
sleep 4
echo " [*] Installation started...."
sleep 3
}

update_system() {
echo "[INFO] Updating system..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get -o Dpkg::Options::="--force-confold" upgrade -y -qq
apt-get remove --purge -y -qq ufw firewalld exim4 nginx* dropbear* apache2* >/dev/null 2>&1
apt-get autoremove -y -qq
}

install_packages() {
echo "[INFO] Installing packages..."
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq --no-install-recommends \
screen curl jq bzip2 gzip vnstat coreutils rsyslog iftop zip unzip git \
apt-transport-https build-essential wget figlet python3 python3-pip make cmake \
net-tools nano sed gnupg gnupg1 bc shc libxml-parser-perl neofetch lsof \
libsqlite3-dev libz-dev gcc g++ libreadline-dev zlib1g-dev libssl-dev \
dropbear fail2ban nginx certbot iptables-persistent
if ! dpkg -s nginx >/dev/null 2>&1; then
echo "[ERROR] nginx failed to install"
exit 1
fi
}

run_scripts() {
# core/validator.sh was never part of this package (only existed on the
# deleted repo) - skip it instead of crashing the loop.
# websocket.sh removed: it duplicated the SSH-WS layer already installed
# by sshws.sh (legacy Node service vs the nginx /ssh -> ws-dropbear bridge),
# which was redundant and an extra failure point.
# wireguard.sh removed from the automatic flow: it downloads and runs an
# external community installer, re-enables IPv6 to work, and prompts
# interactively for client details — all three conflict with this
# package's goals (local-only install, IPv6 disabled, no useless prompts).
# It stays available as an optional, manual step from the menu.
scripts=("sshws.sh" "xray.sh" "vpn.sh" "setup_zivpn.sh" "setup_dns.sh" "setup_udp.sh" "hysteria2.sh" "tuic.sh" "webpanel.sh")
for script in "${scripts[@]}"; do
local src="${LOCAL_DIR}/core/${script}"
if [[ -f "$src" ]]; then
cp -f "$src" "./${script}"
chmod +x "./${script}"
echo "[INFO] Running $script..."
./"$script"
else
echo "[WARN] core/${script} absent du package local, ignoré." | tee -a "$MISSING_LOG"
fi
done
if [[ ! -f "${LOCAL_DIR}/core/validator.sh" ]]; then
echo "[WARN] core/validator.sh absent du package local (n'existait que sur le dépôt supprimé), ignoré." | tee -a "$MISSING_LOG"
fi
[ -f /root/nsdomain ] && cp /root/nsdomain /etc/slowdns/nsdomain
}

install_menu() {
# expiry.sh was never bundled in this package (trojan.sh and the extra
# protocols below now are, ported from a previous internal build).
for script in dns zivpn expiry domain iptools menu socks ssh status trojan vless vmess netguard port log pps_bot_panel update \
              hysteria2 tuic wireguard shadowsocks vlesstls webpanel webpanel-users; do
if local_install "menu/${script}.sh" "/usr/local/sbin/${script}"; then
chmod +x "/usr/local/sbin/$script"
fi
done
}

install_pps_bot() {
echo "[INFO] Installing PPS Telegram Bot dependencies..."
apt-get install -y python3 python3-pip -qq
pip3 install pyTelegramBotAPI -q
mkdir -p /etc/pps_bot
mkdir -p /etc/pps_bot/modules
if local_install "menu/ppsbot.py" "/etc/pps_bot/ppsbot.py"; then
chmod +x /etc/pps_bot/ppsbot.py
fi
local_install "module/pps_banner_ref.jpg" "/etc/pps_bot/banner.jpg"
echo "[INFO] PPS Bot dependencies installed successfully."
}

install_modules() {
echo "[INFO] Installing Python modules for Telegram Bot..."
mkdir -p /etc/pps_bot/modules
for module in __init__ system_core ssh_core admin_core xray_core zivpn_core; do
if local_install "module/${module}.py" "/etc/pps_bot/modules/${module}.py"; then
chmod +x "/etc/pps_bot/modules/${module}.py"
fi
done
echo "[INFO] Python modules installed successfully."
}

install_uninstaller() {
    if local_install "menu/uninstall.sh" "/usr/local/sbin/uninstall"; then
    chmod +x "/usr/local/sbin/uninstall"
    fi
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
rm -f /root/*.sh 2>/dev/null
rm -f /root/*.pem 2>/dev/null
}

restart_services() {
echo "[*] Enabling and restarting all system services..."
SERVICES=(
ssh dropbear stunnel5 cron nginx vnstat fail2ban
proxy edu xray runn squid openvpn ohp zivpn dnstt udp-custom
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
MYIP=$(cat /etc/ct/ipv4 2>/dev/null)
[ -z "$MYIP" ] && MYIP=$(resolve_ipv4) && echo "$MYIP" > /etc/ct/ipv4
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}            INSTALLATION COMPLETE ☑️            ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}Congratulations! CONTINENT TUNNEL is ready.${NC}"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} Domain: ${domain}"
echo -e "${LN}┃${NC} VPS IP: ${MYIP}"
if [ -f /etc/xray/domain ]; then
echo -e "${LN}┃${NC} Web Panel: https://$(cat /etc/xray/domain)/"
elif [ -f /etc/ct/webpanel/port ]; then
echo -e "${LN}┃${NC} Web Panel: https://${MYIP}/ (domaine requis pour HTTPS)"
fi
echo -e "${LN}┃${NC} Enjoy secure VPN services!"
echo -e "${LN}┃${NC} AutoScript by 🜲 PPS TECH 🜲"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
echo
}

set_version() {
# "version" was never bundled in this package (only existed on the deleted
# repo); write a local marker instead of leaving /etc/version missing.
if ! local_install "docs/version" "/etc/version"; then
date +%Y.%m.%d > /etc/version
fi
local_install "docs/port_info" "/etc/xray/port_info"
}

show_port_info() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                PORT INFORMATION                ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
if [[ -f /etc/xray/port_info ]]; then
cat /etc/xray/port_info
fi
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
}

enable_bbr() {
sysctl -w net.core.default_qdisc=fq
sysctl -w net.ipv4.tcp_congestion_control=bbr
grep -q "net.core.default_qdisc" /etc/sysctl.conf || echo "net.core.default_qdisc = fq" >> /etc/sysctl.conf
grep -q "net.ipv4.tcp_congestion_control" /etc/sysctl.conf || echo "net.ipv4.tcp_congestion_control = bbr" >> /etc/sysctl.conf
sysctl -p
}

main() {
check_root_virt
check_os
setup_host_time
prepare_env
update_system
install_packages
install_banner
install_core_library
check_license
show_tns
run_scripts
install_menu
install_pps_bot
install_modules
install_uninstaller
setup_profile
setup_autoreboot
setup_autolog
setup_autoexp
enable_bbr
restart_services
set_version
# NOTE: previously this called /usr/local/sbin/update right after a fresh
# install. update.sh only re-downloads from the (deleted) online repo, so
# running it here just overwrote/corrupted the files we just installed
# locally. Removed - nothing to update immediately after a fresh install.
show_port_info
pps_completed
cleanner
echo "🜲 CONTINENT TUNNEL has been successfully installed ☑️😼."
echo "Installation finished☑️. Server will auto reboot in 10 seconds."
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
echo "by 🜲 PPS TECH "
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲 PPS TECH ━━━━━━━━━━━━━━━━━━━━●${NC}"
sleep 10
reboot
}
main