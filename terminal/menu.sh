#!/usr/bin/env bash
# CONTINENT TUNNEL — terminal menu (full English, no language switch).
# ASCII title, green/blue framing, adapts to no-TTY (CI/scripts).
set -uo pipefail

GREEN='\033[0;32m'; BLUE='\033[0;34m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
[ -t 1 ] || { GREEN=''; BLUE=''; RED=''; CYAN=''; NC=''; }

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
  echo -e "${GREEN} 3)${NC} Access & Accounts"
  echo -e "${GREEN} 4)${NC} Configurations"
  echo -e "${GREEN} 5)${NC} Quotas"
  echo -e "${GREEN} 6)${NC} Statistics"
  echo -e "${GREEN} 7)${NC} Settings"
  echo -e "${GREEN} 8)${NC} Super admin (username, credentials)"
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
    8) super_admin_menu ;;
    0) exit 0 ;;
    *) echo -e "${RED}Invalid choice${NC}"; sleep 1 ;;
  esac
  read -rp "Enter to continue..." _
  main_menu
}

show_dashboard() { banner; echo "--- Dashboard ---"; api /api/stats/traffic | head -c 2000; echo; }
show_clients()   { banner; echo "--- Clients (server-side search, pagination) ---"; api "/api/clients/?per=20" | head -c 3000; echo; }
show_users()     { banner; echo "--- Access & Accounts (grouped by creator) ---"; api "/api/users/?per=50&group=creator" | head -c 3000; echo; }
show_configs()   { banner; echo "--- Configurations ---"; api "/api/configs/" | head -c 2000; echo; }
show_quotas()    { banner; echo "--- My quota ---"; api "/api/quotas/me"; echo; }
show_stats()     { banner; echo "--- Traffic (real bytes) ---"; api "/api/stats/traffic" | head -c 3000; echo; }
show_settings()  { banner; echo "--- Panel address ---"; api "/api/settings/panel"; echo; }

super_admin_menu() {
  banner
  echo -e "${BLUE}┌─ Super admin ──────────────────────────────┐${NC}"
  echo -e "${BLUE}│${NC} a) Show my username / role            ${BLUE}│${NC}"
  echo -e "${BLUE}│${NC} b) Reset credentials of an account    ${BLUE}│${NC}"
  echo -e "${BLUE}│${NC} c) Audit log (last events)            ${BLUE}│${NC}"
  echo -e "${BLUE}│${NC} d) Uninstall CONTINENT TUNNEL         ${BLUE}│${NC}"
  echo -e "${BLUE}│${NC} b) Back                               ${BLUE}│${NC}"
  echo -e "${BLUE}└──────────────────────────────────────────┘${NC}"
  read -rp "Choice: " sc
  case "$sc" in
    a) echo "Username: ${CT_USER:-?} — full profile: http(s)://<domain>/" ;;
    b) read -rp "Account username to reset: " tu
       read -rp "New password (empty = generate): " np
       RID=$(api "/api/users/?q=$tu" | sed -n 's/.*"id":"\([^"]*\)".*/\1/p' | head -n1)
       if [ -n "$RID" ]; then
         api "POST" >/dev/null 2>&1 # placeholder no-op
         curl -s -X POST -H "Authorization: Bearer ${CT_TOKEN:-}" -H 'Content-Type: application/json' \
           -d "{\"password\":\"$np\"}" "http://127.0.0.1:8000/api/users/$RID/reset-password"
         echo
       else echo "Account not found"; fi ;;
    c) api "/api/audit/?per=20" | head -c 3000; echo ;;
    d) bash installer/uninstall.sh ;;
    *) return ;;
  esac
}

# Session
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
