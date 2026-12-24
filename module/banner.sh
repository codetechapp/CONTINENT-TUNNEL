#!/bin/bash
# module/banner.sh — WELCOME TO / CONTINENT (block art, blue, bold) / TUNNEL
# Shown when the menu is launched and at every new SSH session
# (installed as /etc/profile.d/continent-banner.sh, see pps.sh install_banner).
#
# IMPORTANT: colors MUST be declared with $'...' (ANSI-C quoting), not
# plain '...' — plain single quotes store the literal backslash text
# "\033[1;34m" instead of a real escape byte, which is why earlier builds
# printed raw \033[... codes instead of actual colors.

BLUE=$'\033[1;34m'
BOLD=$'\033[1m'
NC=$'\033[0m'

term_width() { tput cols 2>/dev/null || echo 80; }

strip_ansi() { printf '%s' "$1" | sed -E 's/\x1b\[[0-9;]*m//g'; }

# center_line <text>  -> centered, ANSI-aware (printf %b interprets \033)
center_line() {
  local line="$1"
  local width; width=$(term_width)
  local plain; plain=$(strip_ansi "$line")
  local len=${#plain}
  if (( len >= width )); then printf '%b\n' "$line"; return; fi
  local pad=$(( (width - len) / 2 ))
  printf '%*s' "$pad" ""
  printf '%b\n' "$line"
}

# A big block font (toilet mono12 or figlet big) for a 9-letter word like
# "CONTINENT" renders 80-100+ columns wide. On a narrow mobile SSH client
# (commonly 40-55 cols) that just wraps into broken garbage instead of a
# banner, so only attempt it when the terminal is actually wide enough;
# otherwise fall back to a compact banner that always fits.
print_continent_block() {
  local width; width=$(term_width)
  local tool=""
  if command -v toilet >/dev/null 2>&1; then tool="toilet -f mono12 -F border"
  elif command -v figlet >/dev/null 2>&1; then tool="figlet -f big"
  fi

  if [ -n "$tool" ] && [ "$width" -ge 90 ]; then
    while IFS= read -r line; do
      center_line "${BLUE}${BOLD}${line}${NC}"
    done < <($tool "CONTINENT" 2>/dev/null)
  else
    center_line "${BLUE}${BOLD}▄▀ CONTINENT ▀▄${NC}"
  fi
}

ensure_ascii_tool() {
  command -v toilet >/dev/null 2>&1 && return 0
  command -v figlet >/dev/null 2>&1 && return 0
  apt-get install -y -qq toilet >/dev/null 2>&1 || apt-get install -y -qq figlet >/dev/null 2>&1
}

show_welcome_banner() {
  ensure_ascii_tool
  echo ""
  center_line "${BOLD}WELCOME TO${NC}"
  print_continent_block
  center_line "${BOLD}TUNNEL${NC}"
  echo ""
}

show_welcome_banner
