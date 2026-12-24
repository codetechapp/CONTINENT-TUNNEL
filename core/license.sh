#!/bin/bash
# core/license.sh — Continent Tunnel license gate
#
# module/runway.json on the "main" branch of the repo (SERVER_HOST) is the
# single source of truth. It is NEVER downloaded to disk here: it's read
# straight into a shell variable over HTTPS (raw.githubusercontent.com) and
# discarded when the shell exits, so there is nothing on the VPS a client
# could edit to fake a license.
#
# runway.json format (managed manually by you, on GitHub):
# [
#   { "key": "AB12-CD34-EF56", "ips": ["102.23.45.6"], "expires": "2026-12-31", "note": "client A" },
#   { "key": "ZZ99-YY88-XX77", "ips": ["1.2.3.4", "5.6.7.8"], "expires": "2027-03-01", "note": "client B, 2 VPS" }
# ]
# - "ips" can hold one IP (key tied to a single VPS) or several (same key
#   shared across multiple VPS you allow).
# - "expires" is whatever date you choose per key.

: "${SERVER_HOST:=https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
readonly RUNWAY_URL="${SERVER_HOST}/module/runway.json"

check_license() {
  command -v jq >/dev/null 2>&1 || apt-get install -y jq -qq
  local vps_ip="$MYIP"
  [ -z "$vps_ip" ] && vps_ip=$(curl -4 -s --max-time 5 ifconfig.me 2>/dev/null || wget -4 -qO- --timeout=5 ipv4.icanhazip.com 2>/dev/null)

  while true; do
    clear
    k_frame_title "LICENSE PANEL" "Vérification en ligne — activation liée à cette IP"
    k_frame_line "VPS IP : ${vps_ip}" "${K_WHITE}"
    echo ""
    read -rp "  Clé de licence : " lic_key
    [ -z "$lic_key" ] && { echo -e "${K_RED} La clé ne peut pas être vide.${K_RESET}"; sleep 2; continue; }

    echo -e "${K_DIM} Vérification en cours...${K_RESET}"
    local remote_json
    remote_json=$(curl -fsSL --max-time 10 "$RUNWAY_URL" 2>/dev/null)

    if [ -z "$remote_json" ]; then
      clear
      k_frame_title "LICENSE PANEL" "Erreur réseau"
      k_frame_line "Could not reach the license server." "${K_RED}"
      k_frame_line "Vérifie la connexion internet du VPS et réessaie." "${K_RED}"
      echo ""
      read -n 1 -s -r -p "  Press any key to retry..."
      continue
    fi

    local expires
    expires=$(printf '%s' "$remote_json" | jq -r --arg key "$lic_key" --arg ip "$vps_ip" \
      '[.[] | select(.key == $key) | select(.ips | index($ip) != null) | .expires][0] // empty' 2>/dev/null)

    if [ -z "$expires" ]; then
      clear
      k_frame_title "LICENSE PANEL" "Accès refusé"
      k_frame_line "Clé invalide ou IP non associée à cette clé." "${K_RED}"
      echo ""
      echo "  [1] Réessayer   [2] Quitter"
      read -rp "  > " lic_choice
      [ "$lic_choice" = "2" ] && { rm -f /root/*.sh 2>/dev/null; exit 1; }
      continue
    fi

    if [[ "$expires" < "$(date +%Y-%m-%d)" ]]; then
      clear
      k_frame_title "LICENSE PANEL" "Licence expirée"
      k_frame_line "Cette clé a expiré le ${expires}." "${K_RED}"
      k_frame_line "Contacte PPS Tech pour la renouveler." "${K_RED}"
      echo ""
      read -n 1 -s -r -p "  Press any key to exit..."
      rm -f /root/*.sh 2>/dev/null
      exit 1
    fi

    clear
    k_frame_title "LICENSE PANEL" "Licence valide ☑"
    k_frame_line "Expire le : ${expires}" "${K_GREEN}"
    sleep 2
    break
  done
  unset remote_json lic_key
}
