#!/bin/bash
LN='\e[34m'
BG='\e[44m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'
port_info() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                PORT INFORMATION                ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} • Nginx (panel/domaine)      : 443"
echo -e "${LN}┃${NC} • SSH DIRECT (OpenSSH)       : 22"
echo -e "${LN}┃${NC} • SSH PAYLOAD                : 80"
echo -e "${LN}┃${NC} • SSH WEBSOCKET + TLS (WSS)  : 443"
echo -e "${LN}┃${NC} • SSH WEBSOCKET (NTLS)       : 80"
echo -e "${LN}┃${NC} • Dropbear (backend interne) : 8888"
echo -e "${LN}┃${NC} • OpenVPN TCP                : 1194"
echo -e "${LN}┃${NC} • OpenVPN UDP                : 2200"
echo -e "${LN}┃${NC} • Squid Proxy                : 3128, 8080"
echo -e "${LN}┃${NC} • OHP                        : 8000"
echo -e "${LN}┃${NC} • Slow DNS (dnstt)           : UDP 53"
echo -e "${LN}┃${NC} • UDP Custom                 : 1-65535"
echo -e "${LN}┃${NC} • ZIVPN UDP                  : 5667"
echo -e "${LN}┃${NC} • VMESS/VLESS/TROJAN TLS     : 443"
echo -e "${LN}┃${NC} • VMESS/VLESS/TROJAN NTLS    : 80"
echo -e "${LN}┃${NC} • Hysteria2 / TUIC           : UDP 443"
echo -e "${LN}┃${NC} • WireGuard                  : UDP 51820"
echo -e "${LN}●━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━●${NC}"
echo -e "${LN}┃${NC} • XRAY CUSTOM PATH PORT"
echo -e "${LN}┃${NC} "
echo -e "${LN}┃${NC} • VMESS HTTPS                 : $(grep -w "VMESS CUSTOM TLS" /etc/xray/port_info | cut -d: -f2 | tr -d ' ')"
echo -e "${LN}┃${NC} • VMESS HTTP                  : $(grep -w "VMESS CUSTOM NTLS" /etc/xray/port_info | cut -d: -f2 | tr -d ' ')"
echo -e "${LN}┃${NC} • VLSSS HTTPS                 : $(grep -w "VLESS CUSTOM TLS" /etc/xray/port_info | cut -d: -f2 | tr -d ' ')"
echo -e "${LN}┃${NC} • VLESS HTTP                  : $(grep -w "VLESS CUSTOM NTLS" /etc/xray/port_info | cut -d: -f2 | tr -d ' ')"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo ""
read -n 1 -s -r -p " Press any key to return..."
menu
}
port_info
