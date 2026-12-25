#!/bin/bash
clear
LN='\e[34m'
BG='\e[44m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                    WEB PANEL                    ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"

if [ ! -f /etc/ct/webpanel/port ]; then
echo -e "${LN}┃${NC} ${RD}Web panel not installed.${NC}"
echo ""
read -n 1 -s -r -p "Press any key to return to the menu..."
menu
exit 0
fi

port=$(cat /etc/ct/webpanel/port)
admin_user=$(cat /etc/ct/webpanel/admin_user_plain 2>/dev/null)
admin_pass=$(cat /etc/ct/webpanel/admin_pass_plain 2>/dev/null)
myip=$(cat /etc/ct/ipv4 2>/dev/null)
status="OFF"
systemctl is-active --quiet ct-webpanel && status="ON"

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} Status      : ${GR}${status}${NC}"
echo -e "${LN}┃${NC} Link        : http://${myip}:${port}/"
echo -e "${LN}┃${NC} Username    : ${admin_user}"
echo -e "${LN}┃${NC} Password    : ${admin_pass}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┃${NC} ${RD}Restrict access via your firewall if this VPS is public.${NC}"
echo ""
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} [01] Change the panel port"
echo -e "${LN}┃${NC} [02] Reset to default port"
echo -e "${LN}┃${NC} [00] Back to menu"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
read -rp " Select option : " opt
case $opt in
01|1)
read -rp " New port (1-65535): " newport
/usr/local/sbin/ct-webpanel-setport "$newport"
echo ""
read -n 1 -s -r -p "Press any key to return to the menu..."
webpanel
;;
02|2)
/usr/local/sbin/ct-webpanel-resetport
echo ""
read -n 1 -s -r -p "Press any key to return to the menu..."
webpanel
;;
*)
menu
;;
esac
