#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# CONTINENT TUNNEL — terminal UI helpers
# Frames with "extrémités en point" (╭ ─ ╮ │ ╰ ╯), width 66, centered titles
# — the exact style of the original installer (core/ui.sh of the v1 script),
# restored at the owner's request, in an ocean-blue palette.
# ══════════════════════════════════════════════════════════════════════════
K_CYAN='\033[38;5;81m';  K_BLUE='\033[38;5;39m';  K_GREEN='\033[38;5;78m'
K_YELLOW='\033[38;5;179m'; K_RED='\033[38;5;167m'; K_WHITE='\033[97m'
K_BOLD='\033[1m'; K_DIM='\033[2m'; K_RESET='\033[0m'
[ -t 1 ] || { K_CYAN=''; K_BLUE=''; K_GREEN=''; K_YELLOW=''; K_RED=''; K_WHITE=''; K_BOLD=''; K_DIM=''; K_RESET=''; }
K_FRAME_WIDTH=${K_FRAME_WIDTH:-66}

strip_ansi() { printf '%s' "$1" | sed -E 's/\x1b\[[0-9;]*m//g'; }

center_text() {
  local text="$1" width="${2:-$K_FRAME_WIDTH}" color="${3:-}" visible len total left right
  visible=$(strip_ansi "$text"); len=${#visible}
  if (( len >= width )); then printf '%b' "${color}${text}${K_RESET}"; return; fi
  total=$(( width - len )); left=$(( total / 2 )); right=$(( total - left ))
  printf '%*s' "$left" ""; printf '%b' "${color}${text}${K_RESET}"; printf '%*s' "$right" ""
}

k_frame_top()    { printf '%b\n' "${K_CYAN}╭$(printf '─%.0s' $(seq 1 "$K_FRAME_WIDTH"))╮${K_RESET}"; }
k_frame_bottom() { printf '%b\n' "${K_CYAN}╰$(printf '─%.0s' $(seq 1 "$K_FRAME_WIDTH"))╯${K_RESET}"; }

k_frame_line() {  # centered closed line inside the frame
  local text="$1" color="${2:-$K_WHITE}"
  printf '%b' "${K_CYAN}│${K_RESET}"; center_text "$text" "$K_FRAME_WIDTH" "$color"; printf '%b\n' "${K_CYAN}│${K_RESET}"
}

k_frame_title() { # full boxed centered header
  k_frame_top
  k_frame_line "$1" "${K_BOLD}${K_WHITE}"
  [ -n "${2:-}" ] && k_frame_line "$2" "${K_DIM}${K_WHITE}"
  k_frame_bottom
}

k_frame_line_lr() { # left/right text inside the frame
  # real VPS bug 2026-12-25: printf '%b' "… %b" "$l" printed a LITERAL %b
  # (and %buser/%buptime appeared raw) — build the string, one %b, no traps.
  local l="$1" r="$2" lv rv gap
  lv=$(strip_ansi "$l"); rv=$(strip_ansi "$r")
  gap=$(( K_FRAME_WIDTH - ${#lv} - ${#rv} - 2 ))
  (( gap < 1 )) && gap=1
  printf '%b' "${K_CYAN}│${K_RESET} ${l}"
  printf '%*s' "$gap" ""
  printf '%b\n' " ${r} ${K_CYAN}│${K_RESET}"
}

k_sep() { printf '%b\n' "${K_BLUE}$(printf '─%.0s' $(seq 1 $((K_FRAME_WIDTH + 2))))${K_RESET}"; }

k_opt() {  # menu option line in a closed frame: [key] label
  # real VPS bug 2026-12-25: printf '%b' "…[%s]…" "$key" printed a LITERAL [%s]
  # for every menu entry — the key is now expanded before printing.
  local key="$1" label="$2" color="${3:-$K_GREEN}"
  printf '%b' "${K_CYAN}│${K_RESET}  ${color}[${key}]${K_RESET} ${label}"
  local used=$(( ${#key} + 6 + $(strip_ansi "$label" | wc -c) ))
  local pad=$(( K_FRAME_WIDTH - used )); (( pad < 1 )) && pad=1
  printf '%*s%b\n' "$pad" "" "${K_CYAN}│${K_RESET}"
}

k_ok()   { printf '%b\n' "  ${K_GREEN}✓${K_RESET} $1"; }
k_warn() { printf '%b\n' "  ${K_YELLOW}⚠${K_RESET} $1"; }
k_err()  { printf '%b\n' "  ${K_RED}✗${K_RESET} $1"; }
