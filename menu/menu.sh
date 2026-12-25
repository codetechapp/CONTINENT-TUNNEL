#!/bin/bash
clear
[ -f /usr/local/lib/continent/banner.sh ] && bash /usr/local/lib/continent/banner.sh
LN='\e[34m'
BG='\e[44m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'
domain=$(cat /etc/xray/domain)
uptime="$(uptime -p | cut -d " " -f 2-10)"
# IPv4 is resolved once at install time and cached (see pps.sh:resolve_ipv4)
# instead of hitting an external lookup service on every single menu draw
# (was slow, and any single blocked/rate-limited source made this show
# "N/A" forever — this was also using the wrong variable name: MYIP was
# set above but the line printed ${IPV4:-N/A}, which was never set).
IPV4=$(cat /etc/ct/ipv4 2>/dev/null)
if [[ ! "$IPV4" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]]; then
IPV4=$(curl -4 -s --max-time 5 ifconfig.me 2>/dev/null || curl -4 -s --max-time 5 ipv4.icanhazip.com 2>/dev/null)
[[ "$IPV4" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] && { mkdir -p /etc/ct; echo "$IPV4" > /etc/ct/ipv4; }
fi
MYIP="$IPV4"
# IPv6 is disabled system-wide, nothing to show.
VERSION_FILE="/etc/version"
INSTALLED_VERSION=$(cat "$VERSION_FILE" 2>/dev/null || echo "0.0")
UPDATE_AVAILABLE=0
# NOTE: this used to curl "$SERVER_HOST/version" 
# repo) on every single menu load. Since that repo is gone, GitHub returned
# a 404 page as plain text, curl exits 0 anyway (no -f flag was used), so
# LATEST_VERSION ended up literally being the string "404: Not Found" -
# which compared as "greater" than the installed version, so
# UPDATE_AVAILABLE was wrongly set to 1 on almost every menu load, which in
# turn wget-overwrote /usr/local/sbin/update with another 404 page every
# time (turning the "update" command itself into a broken file). That's the
# most likely cause of the intermittent breakage. There is no remote
# version source anymore, so the online check is simply disabled below.

if [ -f /etc/os-release ]; then
. /etc/os-release
OS="$NAME"
VER="$VERSION_ID"
else
OS=$(uname -s)
VER=$(uname -r)
fi

nginx=$(systemctl is-active nginx)
if [[ $nginx == "active" ]]; then
status_nginx="${GR}RUN${NC}"
else
status_nginx="${RD}OFF${NC}"
fi

xray=$(systemctl is-active xray)
if [[ $xray == "active" ]]; then
status_xray="${GR}RUN${NC}"
else
status_xray="${RD}OFF${NC}"
fi

if systemctl is-active --quiet ws-dropbear.service; then
status_ws="${GR}RUN${NC}"
else
status_ws="${RD}OFF${NC}"
fi

confirm_update() {
clear
echo -e "${RD}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${RD}┃${NC}  Confirm update to v${LATEST_VERSION} ? (yes/y)${NC}"
echo -e "${RD}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
read -p "  Your choice: " confirm
confirm=$(echo "$confirm" | tr '[:upper:]' '[:lower:]')
if [[ "$confirm" == "yes" || "$confirm" == "y" ]]; then
update
else
menu
fi
}

confirm_uninstall() {
clear
echo -e "${RD}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${RD}┃${NC}  ⚠️  WARNING: This will remove ALL components!${NC}"
echo -e "${RD}┃${NC}  Are you sure you want to uninstall? (yes/y)${NC}"
echo -e "${RD}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
read -p "  Your choice: " confirm
confirm=$(echo "$confirm" | tr '[:upper:]' '[:lower:]')
if [[ "$confirm" == "yes" || "$confirm" == "y" ]]; then
clear
uninstall
else
menu
fi
}

clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}               🜲 CONTINENT TUNNEL              ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC}  OS         : $OS $VER"
echo -e "${LN}┃${NC}  UPTIME     : $uptime"
echo -e "${LN}┃${NC}  IPv4       : ${IPV4:-N/A}"
echo -e "${LN}┃${NC}  DOMAIN     : $domain"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC}   NGINX : [$(echo -e ${status_nginx})]    XRAY : [$(echo -e ${status_xray})]    WS : [$(echo -e ${status_ws})]"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                      MENU                      ${NC} ${LN}┃${NC}"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} [01] • SSH/WS MENU        [04] • TROJAN MENU"
echo -e "${LN}┃${NC} [02] • VMESS MENU         [05] • SOCKS MENU"
echo -e "${LN}┃${NC} [03] • VLESS MENU         [06] • ZIVPN MENU"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                     TOOLS                      ${NC} ${LN}┃${NC}"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} [07] • DNS PANEL          [11] • NETGUARD PANEL"
echo -e "${LN}┃${NC} [08] • DOMAIN PANEL       [12] • VPN PORT INFO"
echo -e "${LN}┃${NC} [09] • IPV6 PANEL         [13] • CLEAN VPS LOGS"
echo -e "${LN}┃${NC} [10] • VPS STATUS         [14] • VLESS+TLS MENU"
echo -e "${LN}┃${NC} [15] • ADD TG BOT PANEL   [20] • WEB PANEL"
echo -e "${LN}┃${NC} [21] • PANEL ACCOUNTS"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} [16] • HYSTERIA2 MENU     [18] • WIREGUARD MENU"
echo -e "${LN}┃${NC} [17] • TUIC MENU          [19] • SHADOWSOCKS MENU"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} [88] • REBOOT VPS         [98] • UNINSTALL SCRIPT"
echo -e "${LN}┃${NC} [00] • EXIT"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲PPS_TECH━━━━━━━━━━━━━━━━━━━━●${NC}"

if [ "$UPDATE_AVAILABLE" -eq 1 ]; then
echo -e "${RD}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${RD}┃${NC} ${RD}[99] • UPDATE SCRIPT (v${LATEST_VERSION})${NC}"
echo -e "${RD}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
fi

VERSION=$(cat /etc/version)
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} • VERSION      : ${VERSION}"
echo -e "${LN}┃${NC} • SCRIPT BY    : 🜲 PPS_TECH"
echo -e "${LN}┃${NC} • OUR CONTACT  : +237 690159535"
echo -e "${LN}┃${NC} • OUR CHANNEL  : https://t.me/ppssurf"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━🜲PPS_TECH━━━━━━━━━━━━━━━━━━━━●${NC}"
echo ""
read -p " Select menu :  " opt
echo ""

case $opt in
1 | 01) clear ; /usr/local/sbin/ssh ;;
2 | 02) clear ; vmess ;;
3 | 03) clear ; vless ;;
4 | 04) clear ; trojan ;;
5 | 05) clear ; socks ;;
6 | 06) clear ; zivpn ;;
7 | 07) clear ; dns ;;
8 | 08) clear ; domain ;;
9 | 09) clear ; iptools ;;
10) clear ; status ;;
11) clear ; netguard ;;
12) clear ; port ;;
13) clear ; log ;;
14) clear ; vlesstls ;;
15) clear ; pps_bot_panel ;;
16) clear ; hysteria2 ;;
17) clear ; tuic ;;
18) clear ; wireguard ;;
19) clear ; shadowsocks ;;
20) clear ; webpanel ;;
21) clear ; bash /usr/local/sbin/webpanel-users ;;
88) reboot ;;
98) confirm_uninstall ;;
99) clear ; confirm_update ;;
0 | 00) exit ;;
*) clear ; menu ;;
esac