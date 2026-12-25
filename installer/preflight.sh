#!/usr/bin/env bash
# CONTINENT TUNNEL — preflight checks shared by installer/install.sh and tests.
#
# Why this file exists (real-world failures seen on a customer VPS, 2026-12-25):
#  1. Another service (e.g. a Docker container) already listening on port 80 made
#     nginx unable to start; certbot then failed and the installer printed a
#     misleading "DNS / firewall" message. The installer must detect an occupied
#     port BEFORE doing anything and name the process that holds it.
#  2. `tar -xzf … -C /tmp/ct-sb` fails on a fresh machine because tar does NOT
#     create the -C directory (unlike unzip -d). With `set -u` (no -e) the
#     failure was silent and the milestone was still recorded as done.
#
# All functions here are side-effect free unless stated, and CT_BIN_DIR can be
# overridden so the regression tests can exercise the REAL logic without root.

# ct_port_occupants <port> — print every listener on <port> with its process.
# Uses ss (iproute2). Output is empty when the port is free.
ct_port_occupants() {
  local p="$1"
  ss -ltnp "( sport = :$p )" 2>/dev/null | awk 'NR>1 && /LISTEN/ {print "    " $0}'
  # If the listener is a docker-proxy, name the container(s) explicitly.
  if command -v docker >/dev/null 2>&1 && ss -ltnp "( sport = :$p )" 2>/dev/null | grep -q LISTEN; then
    local dk
    dk=$(docker ps --format '{{.Names}} -> {{.Ports}}' 2>/dev/null | grep ":$p" || true)
    [ -n "$dk" ] && printf '    Docker: %s\n' "$dk"
  fi
}

# ct_assert_ports_free <port...> — fail with a precise, actionable message if any
# of the given TCP ports is already in LISTEN state on this machine.
ct_assert_ports_free() {
  local busy=0 p
  for p in "$@"; do
    if ss -ltn "( sport = :$p )" 2>/dev/null | grep -q LISTEN; then
      if [ "$busy" = 0 ]; then echo ""; fi
      echo "[CT[ERROR] Port $p is ALREADY USED by another process on this VPS."
      echo "  CONTINENT TUNNEL needs this port (80 = panel HTTP + SSH payload, 443 = HTTPS/WSS)."
      echo "  Holder:"
      ct_port_occupants "$p"
      echo "  See it yourself : ss -ltnp 'sport = :$p'"
      echo "                    docker ps --format '{{.Names}} -> {{.Ports}}' 2>/dev/null | grep :$p"
      echo "  Then STOP that service/container and re-run the installer."
      echo ""
      busy=1
    fi
  done
  [ "$busy" = 0 ]
}

# ct_heal_engine_binaries <pkg_dir> — make sure xray and sing-box binaries are
# installed and working. Creates the extraction directories first (tar -C does
# NOT create them — that was the bug) and fails loudly on any error.
# CT_BIN_DIR defaults to /usr/local/bin (tests override it).
ct_heal_engine_binaries() {
  local pkg="$1"
  local bindir="${CT_BIN_DIR:-/usr/local/bin}"
  mkdir -p "$bindir" /tmp/ct-xray /tmp/ct-sb || return 1
  if [ ! -x "$bindir/xray" ]; then
    unzip -o -q "$pkg/module/bin/Xray-linux-64.zip" -d /tmp/ct-xray || return 1
    install -m755 /tmp/ct-xray/xray "$bindir/xray" || return 1
  fi
  if [ ! -x "$bindir/sing-box" ]; then
    tar -xzf "$pkg/module/bin/sing-box.tar.gz" -C /tmp/ct-sb || return 1
    install -m755 /tmp/ct-sb/sing-box-*/sing-box "$bindir/sing-box" || return 1
  fi
  rm -rf /tmp/ct-xray /tmp/ct-sb
  "$bindir/xray" version >/dev/null 2>&1 || "$bindir/xray" --version >/dev/null 2>&1 || return 1
  "$bindir/sing-box" version >/dev/null 2>&1 || return 1
  return 0
}

# ct_open_firewall_for_panel — if ufw is ACTIVE, open the ports the panel and
# SSH need (80/443/tcp) without ever locking the admin out (22 first).
# Real incident (2026-12-25): VPS with ufw enabled → nothing in the installer
# opened 80/443 → Let's Encrypt HTTP-01 could never succeed even with nginx
# running and port 80 free. Idempotent; does nothing when ufw is absent or
# inactive (we never enable a firewall the admin chose not to run).
ct_open_firewall_for_panel() {
  command -v ufw >/dev/null 2>&1 || return 0
  ufw status 2>/dev/null | head -1 | grep -q "Status: active" || return 0
  ufw allow 22/tcp  >/dev/null 2>&1 || true   # never lock the admin out
  ufw allow 80/tcp  >/dev/null 2>&1 || return 1
  ufw allow 443/tcp >/dev/null 2>&1 || return 1
  return 0
}

# ct_ufw_is_active — helper for logging.
ct_ufw_is_active() {
  command -v ufw >/dev/null 2>&1 && ufw status 2>/dev/null | head -1 | grep -q "Status: active"
}
