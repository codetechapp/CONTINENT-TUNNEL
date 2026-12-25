#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# CONTINENT TUNNEL — safe update tool (§10)
#   update.sh version   → installed version (single source: ct_ui.sh)
#   update.sh check     → compare with the version published on the main branch
#   update.sh apply     → backup + pull + sync + service restart + health check
#
# DATA SAFETY (owner requirement): apply NEVER touches /etc/ct (secrets,
# local.secret, bot.env), /var/lib/ct (database), node configs, licenses or
# Runway.json. Only the program files (backend/panel/terminal/bot) are
# replaced, and a timestamped backup of them is kept for rollback.
# ══════════════════════════════════════════════════════════════════════════
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
. "$HERE/ct_ui.sh"          # CT_VERSION — the single version source

CT_HOME="${CT_HOME:-/opt/continent-tunnel}"
REPO_DIR="${CT_REPO_DIR:-/root/CONTINENT-TUNNEL}"
API="${CT_API:-http://127.0.0.1:8000}"
VERSION_URL="${CT_VERSION_URL:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/terminal/ct_ui.sh}"

remote_version() {
  curl -fsSL --max-time 15 "$VERSION_URL" 2>/dev/null \
    | grep -m1 '^CT_VERSION=' | cut -d'"' -f2
}

cmd_check() {
  local remote
  echo "  Installed version : $CT_VERSION"
  remote=$(remote_version)
  if [ -z "$remote" ]; then
    echo "  ⚠ Cannot reach the version file ($VERSION_URL) — check your network/DNS."
    return 1
  fi
  echo "  Published version : $remote"
  if [ "$remote" = "$CT_VERSION" ]; then
    echo "  ✓ Up to date."
    return 0
  fi
  echo "  ⬆ Update available: $CT_VERSION → $remote"
  echo "    Apply with:  sudo $HERE/update.sh apply"
  return 0
}

cmd_apply() {
  if [ "$(id -u)" != 0 ]; then
    echo "  ✗ Must run as root (files live in /opt and services are restarted)." >&2
    return 1
  fi
  if [ ! -d "$REPO_DIR/.git" ] || [ ! -d "$CT_HOME" ]; then
    echo "  ✗ Expected repo $REPO_DIR and install dir $CT_HOME — set CT_REPO_DIR/CT_HOME." >&2
    return 1
  fi
  local ts backup d
  ts=$(date +%Y%m%d-%H%M%S)
  mkdir -p /etc/ct/backups
  backup="/etc/ct/backups/ct-code-$ts.tar.gz"
  echo "  1/5 Backup of the current program files…"
  tar czf "$backup" -C "$CT_HOME" backend panel terminal bot 2>/dev/null \
    || { echo "  ✗ Backup failed — update ABORTED (nothing changed)." >&2; return 1; }
  echo "     $backup"
  echo "  2/5 git pull (fast-forward only) in $REPO_DIR…"
  git -C "$REPO_DIR" pull --ff-only || { echo "  ✗ git pull failed — update ABORTED." >&2; return 1; }
  echo "  3/5 Sync program files to $CT_HOME…"
  for d in backend panel terminal bot; do
    [ -d "$REPO_DIR/$d" ] || continue
    mkdir -p "$CT_HOME/$d"
    cp -a "$REPO_DIR/$d/." "$CT_HOME/$d/" || { echo "  ✗ Copy failed for $d — restore: tar xzf $backup -C $CT_HOME" >&2; return 1; }
  done
  echo "  4/5 Restart services…"
  systemctl restart continent-backend 2>/dev/null || { echo "  ✗ continent-backend restart failed — restore: tar xzf $backup -C $CT_HOME && systemctl restart continent-backend" >&2; return 1; }
  systemctl restart ct-bot >/dev/null 2>&1 || true   # unit may not exist yet
  echo "  5/5 Health check…"
  local i
  for i in $(seq 1 30); do
    if curl -fsS --max-time 2 "$API/health" >/dev/null 2>&1; then
      echo "  ✓ Update applied — backend healthy. Terminal version: $CT_VERSION"
      echo "    Data, secrets and configurations were NOT modified."
      return 0
    fi
    sleep 1
  done
  echo "  ✗ Backend did not become healthy — rollback:"
  echo "    tar xzf $backup -C $CT_HOME && systemctl restart continent-backend"
  return 1
}

case "${1:-version}" in
  version) echo "$CT_VERSION" ;;
  check)   cmd_check ;;
  apply)   cmd_apply ;;
  *) echo "Usage: $0 {version|check|apply}" >&2; exit 2 ;;
esac
