#!/bin/bash
# ============================================================
#   PPS_TECH VPN — Menu WireGuard
#   Délègue la gestion des clients au script communautaire
#   angristan/wireguard-install (installé par core/wireguard.sh),
#   dont le menu interactif gère déjà add/list/revoke proprement.
# ============================================================
RED='\033[0;31m'; BLUE='\033[0;34m'; GREEN='\033[0;32m'; NC='\033[0m'
TOOL="/etc/ct/tools/wireguard-install.sh"

if [ ! -f "$TOOL" ] || ! command -v wg >/dev/null 2>&1; then
  echo -e "${RED}WireGuard n'est pas installé. Installation en cours...${NC}"
  cp -f /usr/local/lib/continent/core/wireguard.sh /tmp/wireguard_install.sh
  bash /tmp/wireguard_install.sh
fi

echo -e "${GREEN}Ouverture du gestionnaire WireGuard (ajouter/lister/révoquer un client)...${NC}"
sleep 1
bash "$TOOL"
echo ""
read -n 1 -s -r -p " Press any key to return to the PPS_TECH menu..."
clear
menu
