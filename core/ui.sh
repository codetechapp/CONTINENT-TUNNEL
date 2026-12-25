#!/bin/bash
# core/ui.sh — Continent Tunnel shared UI helpers
# Sourced by pps.sh and every menu/*.sh file.
# Fixes the "decalage" issue: box borders have a fixed width, but titles
# printed with a plain echo are NOT centered inside them, so short/long
# titles push the frame off-alignment. center_text() solves this by
# stripping ANSI color codes before measuring width, then padding both
# sides so the visible text lands exactly in the middle of the frame.

export K_CYAN='\033[36m'
export K_MAGENTA='\033[35m'
export K_GREEN='\033[32m'
export K_YELLOW='\033[33m'
export K_RED='\033[31m'
export K_WHITE='\033[37m'
export K_BLUE='\033[34m'
export K_BOLD='\033[1m'
export K_DIM='\033[2m'
export K_RESET='\033[0m'

# Default interior width of a frame (characters between the two vertical
# borders). Every box-drawing helper below uses this unless overridden.
export K_FRAME_WIDTH=${K_FRAME_WIDTH:-66}

# strip_ansi <string>  -> prints the string with color codes removed
strip_ansi() {
  printf '%s' "$1" | sed -E 's/\x1b\[[0-9;]*m//g'
}

# center_text <text> <width> [color]
# Prints <text> padded with spaces on both sides so it is centered
# within <width> visible columns. Odd leftover space goes on the right.
center_text() {
  local text="$1"
  local width="${2:-$K_FRAME_WIDTH}"
  local color="${3:-}"
  local visible
  visible=$(strip_ansi "$text")
  local len=${#visible}
  if (( len >= width )); then
    printf '%b' "${color}${text}${K_RESET}"
    return
  fi
  local total_pad=$(( width - len ))
  local left=$(( total_pad / 2 ))
  local right=$(( total_pad - left ))
  printf '%*s' "$left" ""
  printf '%b' "${color}${text}${K_RESET}"
  printf '%*s' "$right" ""
}

# k_frame_top / k_frame_bottom  -> draws the border line only
k_frame_top()    { printf '%b\n' "${K_CYAN}╭$(printf '─%.0s' $(seq 1 "$K_FRAME_WIDTH"))╮${K_RESET}"; }
k_frame_bottom() { printf '%b\n' "${K_CYAN}╰$(printf '─%.0s' $(seq 1 "$K_FRAME_WIDTH"))╯${K_RESET}"; }

# k_frame_line <text> [color]  -> one centered, CLOSED line inside the frame
k_frame_line() {
  local text="$1"
  local color="${2:-$K_WHITE}"
  printf '%b' "${K_CYAN}│${K_RESET}"
  center_text "$text" "$K_FRAME_WIDTH" "$color"
  printf '%b\n' "${K_CYAN}│${K_RESET}"
}

# k_frame_title <title> [subtitle]  -> full boxed, centered header
k_frame_title() {
  local title="$1"
  local subtitle="${2:-}"
  k_frame_top
  k_frame_line "$title" "${K_BOLD}${K_WHITE}"
  [ -n "$subtitle" ] && k_frame_line "$subtitle" "${K_DIM}${K_WHITE}"
  k_frame_bottom
}

k_sep() {
  local color="${1:-K_YELLOW}"
  local c="${!color}"
  printf '%b\n' "${c}$(printf '─%.0s' $(seq 1 68))${K_RESET}"
}
