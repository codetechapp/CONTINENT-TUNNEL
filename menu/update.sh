#!/bin/bash
clear
LN='\e[34m'
BG='\e[44m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                     UPDATE                      ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┃${NC} This install runs fully offline: no remote update"
echo -e "${LN}┃${NC} source is configured. To update, reinstall from a"
echo -e "${LN}┃${NC} newer local package (unzip + ./pps.sh)."
echo ""
read -n 1 -s -r -p "Press any key to return to the menu..."
menu
