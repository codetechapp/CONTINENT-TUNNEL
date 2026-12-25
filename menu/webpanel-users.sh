#!/bin/bash
clear
LN='\e[34m'
BG='\e[44m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'

CLI="/opt/ct-webpanel/panel-creds.js"

if [ ! -f "$CLI" ]; then
echo -e "${RD}Web panel is not installed.${NC}"
sleep 2
menu
exit 0
fi

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}          WEB PANEL ACCOUNTS (ADMIN/RESELLER)    ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} Username        Role          Status"
CT_DB_DIR=/etc/ct/webpanel-data node "$CLI" list | while read -r line; do
echo -e "${LN}┃${NC} $line"
done
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo ""
read -rp " Username to modify (0 to cancel): " target
if [ "$target" == "0" ]; then menu; exit 0; fi
read -rp " New username (leave empty to keep current): " new_user
read -rsp " New password (leave empty to keep current): " new_pass
echo ""
CT_DB_DIR=/etc/ct/webpanel-data node "$CLI" set "$target" "$new_user" "$new_pass"
echo ""
read -n 1 -s -r -p "Press any key to return to the menu..."
menu
