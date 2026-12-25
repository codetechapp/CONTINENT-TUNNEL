#!/usr/bin/env bash
# CONTINENT TUNNEL — terminal menu (full English, no language switch).
# ASCII title, green/blue framing, adapts to no-TTY (CI/scripts).
set -uo pipefail

GREEN='\033[0;32m'; BLUE='\033[0;34m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
[ -t 1 ] || { GREEN=''; BLUE=''; RED=''; CYAN=''; NC=''; }   # no TTY → plain

api() { curl -s -H "Authorization: Bearer ${CT_TOKEN:-}" "http://127.0.0.1:8000$1"; }

title() {
  printf '%b' "$BLUE"
  cat <<'EOF'
 ╔══════════════════════════════════════════════════╗
 ║   ██████╗ ███████╗███╗   ██╗███████╗██╗███████╗ ║
 ║   ██╔══██╗██╔════╝████╗  ██║██╔════╝██║██╔════╝ ║
 ║   ██████╔╝█████╗  ██╔██╗ ██║███████╗██║███████╗ ║
 ║   ██╔══██╗██╔══╝  ██║╚██╗██║╚════██║██║╚════██║ ║
 ║   ██║  ██║███████╗██║ ╚████║███████║██║███████║ ║
 ║   ╚═╝  ╚═╝╚══════╝╚═╝  ╚═══╝╚══════╝╚═╝╚══════╝ ║
 ║              T U N N E L                         ║
 ╚══════════════════════════════════════════════════╝
EOF
  printf '%b' "$NC"
  echo -e "${CYAN}                   🜲 PPS_TECH 🜲${NC}"
}

banner() {
  title
  echo -e "${BLUE}┌──────────────────────────────────────────────┐${NC}"
  echo -e "${BLUE}│${NC} ${GREEN}CONTINENT TUNNEL${NC} — admin console      ${BLUE}│${NC}"
  echo -e "${BLUE}└──────────────────────────────────────────────┘${NC}"
}

main_menu() {
  banner
  echo -e "${GREEN} 1)${NC} Dashboard"
  echo -e "${GREEN} 2)${NC} Clients"
  echo -e "${GREEN} 3)${NC} Admins & Resellers"
  echo -e "${GREEN} 4)${NC} Configurations"
  echo -e "${GREEN} 5)${NC} Quotas"
  echo -e "${GREEN} 6)${NC} Statistics"
  echo -e "${GREEN} 7)${NC} Settings"
  echo -e "${RED} 0)${NC} Exit"
  read -rp "Choice: " c
  case "$c" in
    1) show_dashboard ;;
    2) show_clients ;;
    3) show_users ;;
    4) show_configs ;;
    5) show_quotas ;;
    6) show_stats ;;
    7) show_settings ;;
    0) exit 0 ;;
    *) echo -e "${RED}Invalid choice${NC}"; sleep 1 ;;
  esac
  read -rp "Enter to continue..." _
  main_menu
}

show_dashboard() { banner; echo "--- Dashboard ---"; api /api/stats/traffic | head -c 2000; echo; }
show_clients()   { banner; echo "--- Clients (paginated, server-side search) ---"; api "/api/clients/?per=20" | head -c 3000; echo; }
show_users()     { banner; echo "--- Users ---"; api "/api/users/?per=20" | head -c 3000; echo; }
show_configs()   { banner; echo "--- Configurations ---"; api "/api/configs/" | head -c 2000; echo; }
show_quotas()    { banner; echo "--- My quota ---"; api "/api/quotas/me"; echo; }
show_stats()     { banner; echo "--- Traffic (bytes, integer) ---"; api "/api/stats/traffic" | head -c 3000; echo; }
show_settings()  { banner; echo "--- Panel address (super-admin editable) ---"; api "/api/settings/panel"; echo; }

# Session: prompt for panel credentials once, keep token in memory only
if [ -z "${CT_TOKEN:-}" ]; then
  read -rp "Panel username (@name): " CT_USER
  read -rsp "Password: " CT_PASS; echo
  CT_TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login \
    -H 'Content-Type: application/json' \
    -d "{\"username\":\"$CT_USER\",\"password\":\"$CT_PASS\"}" \
    | sed -n 's/.*"access_token":"\([^"]*\)".*/\1/p')
  unset CT_PASS
  [ -z "$CT_TOKEN" ] && { echo -e "${RED}Login failed${NC}"; exit 1; }
fi
main_menu
