#!/bin/bash
LN='\e[38;5;39m'
BG='\e[48;5;24m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'
port_info() {
clear
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${BG}                PORT INFORMATION                ${NC} ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC} ${GR}[ SSH REEL ]${NC}"
echo -e "${LN}┃${NC} • OpenSSH (SSH natif)         : 22"
echo -e "${LN}┃${NC} • Dropbear                    : 109, 143"
echo -e "${LN}┃${NC} • Stunnel5 (TLS -> SSH)       : 447 -> 109"
echo -e "${LN}┃${NC}                                777 -> 22"
echo -e "${LN}┃${NC}                                442 -> 1194 (OVPN)"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} ${GR}[ PARTAGE DU 443 / 80 - NGINX ]${NC}"
echo -e "${LN}┃${NC} • SSH WS / WSS (payload)      : /   sur 80 et 443"
echo -e "${LN}┃${NC}     nginx 443 -> 127.0.0.1:2080 -> 127.0.0.1:109 (Dropbear)"
echo -e "${LN}┃${NC} • VLESS WS                    : /vless        -> 14016"
echo -e "${LN}┃${NC} • VMESS WS                    : /vmess        -> 23456"
echo -e "${LN}┃${NC} • TROJAN WS                   : /trws         -> 25432"
echo -e "${LN}┃${NC} • SHADOWSOCKS WS              : /ssws         -> 30300"
echo -e "${LN}┃${NC} • VLESS gRPC                  : /vless-grpc   -> 24456"
echo -e "${LN}┃${NC} • VMESS gRPC                  : /vmess-grpc   -> 31234"
echo -e "${LN}┃${NC} • TROJAN gRPC                 : /trojan-grpc  -> 33456"
echo -e "${LN}┃${NC} • SHADOWSOCKS gRPC            : /ss-grpc      -> 30310"
echo -e "${LN}┃${NC} • PANEL WEB (HTTPS seul)      : /panel/       -> 127.0.0.1:8787"
echo -e "${LN}┃${NC} • FICHIERS OVPN / PUBLIC      : /public/      -> /home/vps/public_html/"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} ${GR}[ AUTRES SERVICES ]${NC}"
echo -e "${LN}┃${NC} • OpenVPN TCP                 : 1194"
echo -e "${LN}┃${NC} • OpenVPN UDP                 : 2200"
echo -e "${LN}┃${NC} • OHP (OpenVPN over HTTP)     : 8000"
echo -e "${LN}┃${NC} • Squid Proxy                 : 3128, 8080"
echo -e "${LN}┃${NC} • SlowDNS                     : 53/udp -> 5300 -> 22"
echo -e "${LN}┃${NC} • ZIVPN UDP                   : 5667 (5660-5670 rediriges)"
echo -e "${LN}┃${NC} • UDP Custom                  : 36712"
echo -e "${LN}┃${NC} • BadVPN UDP                  : 7100, 7200, 7300"
echo -e "${LN}┃${NC} • DNS (SlowDNS/stubby)        : 443 udp/tcp"
echo -e "${LN}┃${NC}"
echo -e "${LN}┃${NC} Xray ecoute uniquement en local (127.0.0.1), le 443"
echo -e "${LN}┃${NC} public est tenu par nginx (partage TLS par chemin)."
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"
echo -e "${LN}●━━━━━━━━━━━━━━━━━🜲CONTINENT TUNNEL━━━━━━━━━━━━━━━━━●${NC}"
echo ""
read -n 1 -s -r -p " Press any key to return..."
menu
}
port_info
