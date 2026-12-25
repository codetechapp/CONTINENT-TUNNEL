#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# CONTINENT TUNNEL — terminal UI helpers · VERSION 1.0.2
# Single source of truth for the script version (sourced by menu.sh and
# update.sh — the version is never displayed differently in two places).
#
# Presentation (owner requirements §9):
#  - frames adapt to the REAL terminal width (tput cols, clamped, fallback 66)
#  - Unicode display width is measured properly (east-asian wide chars like
#    🜲 count as 2 cells) with a cached, stdlib-only measurement and a plain
#    ${#} fallback — frames never drift because of wide characters
#  - fallback mode (CT_PLAIN=1, TERM=dumb or NO_COLOR): ASCII frames, no color
#  - modern styles: k_section (colored title band), k_opt with indentation
#    levels (section → subsection → option), k_note indented blocks
# ══════════════════════════════════════════════════════════════════════════
CT_VERSION="1.0.2"

# ── color / unicode capability detection ────────────────────────────────────
K_CYAN='\033[38;5;81m';  K_BLUE='\033[38;5;39m';  K_GREEN='\033[38;5;78m'
K_YELLOW='\033[38;5;179m'; K_RED='\033[38;5;167m'; K_WHITE='\033[97m'
K_BOLD='\033[1m'; K_DIM='\033[2m'; K_RESET='\033[0m'
K_HEAD_BG='\033[48;5;24m'   # ocean title band (dark blue background)
K_UNICODE=1
[ -t 1 ] || { K_CYAN=''; K_BLUE=''; K_GREEN=''; K_YELLOW=''; K_RED=''; K_WHITE='';
              K_BOLD=''; K_DIM=''; K_RESET=''; K_HEAD_BG=''; }
[ -n "${NO_COLOR:-}" ] && { K_CYAN=''; K_BLUE=''; K_GREEN=''; K_YELLOW=''; K_RED=''; K_WHITE='';
              K_BOLD=''; K_DIM=''; K_RESET=''; K_HEAD_BG=''; }
[ "${TERM:-}" = "dumb" ] || [ "${CT_PLAIN:-0}" = "1" ] && K_UNICODE=0

# frame width: real terminal width, clamped so frames never overflow; env
# K_FRAME_WIDTH still wins for scripted tests / fixed layouts
if [ -z "${K_FRAME_WIDTH:-}" ]; then
  local_cols=$(tput cols 2>/dev/null || echo 0)
  if [ "$local_cols" -gt 0 ] 2>/dev/null; then
    K_FRAME_WIDTH=$(( local_cols - 4 ))
    [ "$K_FRAME_WIDTH" -lt 40 ] && K_FRAME_WIDTH=40
    [ "$K_FRAME_WIDTH" -gt 96 ] && K_FRAME_WIDTH=96
  else
    K_FRAME_WIDTH=66
  fi
fi

strip_ansi() { printf '%s' "$1" | sed -E 's/\x1b\[[0-9;]*m//g'; }

# display width in cells (wide Unicode chars = 2). Result cached: menus redraw
# the same strings many times, and forking python for every line would be slow.
declare -A _CT_W_CACHE=()
disp_width() {
  local s; s=$(strip_ansi "$1")
  [ -n "${_CT_W_CACHE[$s]+x}" ] && { printf '%s' "${_CT_W_CACHE[$s]}"; return; }
  local w
  if LC_ALL=C grep -q '[^ -~]' <<<"$s" && command -v python3 >/dev/null 2>&1; then
    w=$(python3 -c 'import sys,unicodedata as u
print(sum(2 if u.east_asian_width(c) in ("W","F") else 1 for c in sys.argv[1]))' "$s" 2>/dev/null)
  fi
  w=${w:-${#s}}
  _CT_W_CACHE[$s]=$w
  printf '%s' "$w"
}

# ── choice normalization (§9.1): "01"→"1", "00"→"0", "a"→"A", trim spaces ──
norm_choice() {
  local c="$1"
  # trim leading/trailing whitespace
  c="${c#"${c%%[![:space:]]*}"}"; c="${c%"${c##*[![:space:]]}"}"
  [ -z "$c" ] && return 1
  if [[ "$c" =~ ^[0-9]+$ ]]; then
    c=$((10#$c))            # leading zeros removed: 01→1, 00→0
  elif [[ "$c" =~ ^[a-zA-Z]$ ]]; then
    c="${c^^}"              # lowercase letters accepted: a→A
  fi
  printf '%s' "$c"
}

# read_choice <var> [prompt] — loops until a non-empty choice is entered,
# normalizes it, and prints a clear message instead of closing the menu on a
# bad/empty entry. Returns 1 only on EOF (Ctrl+D) so callers can exit cleanly.
read_choice() {
  local __var="$1" prompt="${2:-  Choice: }" v rc
  while true; do
    read -rp "$prompt" v; rc=$?
    if [ $rc -ne 0 ]; then printf -v "$__var" ''; return 1; fi
    v=$(norm_choice "$v") || v=""
    if [ -n "$v" ]; then printf -v "$__var" '%s' "$v"; return 0; fi
    k_warn "Saisie vide — entrez un numéro ou une lettre proposé(e) dans le menu."
  done
}

# ── frame primitives (Unicode or ASCII fallback) ────────────────────────────
if [ "$K_UNICODE" = "1" ]; then
  K_TL='╭'; K_TR='╮'; K_BL='╰'; K_BR='╯'; K_H='─'; K_V='│'
else
  K_TL='+'; K_TR='+'; K_BL='+'; K_BR='+'; K_H='-'; K_V='|'
fi

hline() { local i; for ((i=0;i<$1;i++)); do printf '%s' "$K_H"; done; }

center_text() {
  local text="$1" width="${2:-$K_FRAME_WIDTH}" color="${3:-}" visible len total left right
  visible=$(strip_ansi "$text"); len=$(disp_width "$visible")
  if (( len >= width )); then printf '%b' "${color}${text}${K_RESET}"; return; fi
  total=$(( width - len )); left=$(( total / 2 )); right=$(( total - left ))
  printf '%*s' "$left" ""; printf '%b' "${color}${text}${K_RESET}"; printf '%*s' "$right" ""
}

k_frame_top()    { printf '%b\n' "${K_CYAN}${K_TL}$(hline "$K_FRAME_WIDTH")${K_TR}${K_RESET}"; }
k_frame_bottom() { printf '%b\n' "${K_CYAN}${K_BL}$(hline "$K_FRAME_WIDTH")${K_BR}${K_RESET}"; }

k_frame_line() {  # centered line inside the frame
  local text="$1" color="${2:-$K_WHITE}"
  printf '%b' "${K_CYAN}${K_V}${K_RESET}"; center_text "$text" "$K_FRAME_WIDTH" "$color"; printf '%b\n' "${K_CYAN}${K_V}${K_RESET}"
}

k_frame_title() { # full boxed centered header
  k_frame_top
  k_frame_line "$1" "${K_BOLD}${K_WHITE}"
  [ -n "${2:-}" ] && k_frame_line "$2" "${K_DIM}${K_WHITE}"
  k_frame_bottom
}

k_frame_line_lr() { # left/right text inside the frame (real-width aligned)
  # real VPS bug 2026-12-25: printf '%b' "… %b" "$l" printed a LITERAL %b —
  # build the string first, a single %b, no format-string traps.
  local l="$1" r="$2" lv rv gap
  lv=$(disp_width "$l"); rv=$(disp_width "$r")
  gap=$(( K_FRAME_WIDTH - lv - rv - 2 ))
  (( gap < 1 )) && gap=1
  printf '%b' "${K_CYAN}${K_V}${K_RESET} ${l}"
  printf '%*s' "$gap" ""
  printf '%b\n' " ${r} ${K_CYAN}${K_V}${K_RESET}"
}

k_sep() { printf '%b\n' "${K_BLUE}$(hline $((K_FRAME_WIDTH + 2)))${K_RESET}"; }

k_opt() {  # menu option: [key] label — optional 4th arg = indentation level
  # real VPS bug 2026-12-25: printf '%b' "…[%s]…" printed a LITERAL [%s].
  local key="$1" label="$2" color="${3:-$K_GREEN}" level="${4:-0}"
  local indent="" i
  for ((i=0;i<level;i++)); do indent+="  "; done
  printf '%b' "${K_CYAN}${K_V}${K_RESET} ${indent}${color}[${key}]${K_RESET} ${label}"
  local used=$(( ${#key} + 6 + ${#indent} + $(disp_width "$label") ))
  local pad=$(( K_FRAME_WIDTH - used )); (( pad < 1 )) && pad=1
  printf '%*s%b\n' "$pad" "" "${K_CYAN}${K_V}${K_RESET}"
}

# modern section title: colored band, full width — visual hierarchy without
# nesting every line in a new frame
k_section() {
  local title="$1"
  printf '%b\n' "${K_HEAD_BG}${K_BOLD} ${title} ${K_RESET}"
}

k_note() {  # indented note block (subsection level)
  printf '%b\n' "${K_DIM}    $1${K_RESET}"
}

k_ok()   { printf '%b\n' "  ${K_GREEN}✓${K_RESET} $1"; }
k_warn() { printf '%b\n' "  ${K_YELLOW}⚠${K_RESET} $1"; }
k_err()  { printf '%b\n' "  ${K_RED}✗${K_RESET} $1"; }
