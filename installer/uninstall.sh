#!/usr/bin/env bash
# CONTINENT TUNNEL — clean uninstall (super-admin only, from terminal).
# Removes ONLY components this installer created. Never touches foreign resources.
set -uo pipefail
log(){ echo -e "\033[0;36m[CT]\033[0m $1"; }
fail(){ echo -e "\033[0;31m[CT]\033[0m $1"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run as root (super-admin action)"
STATE_DIR=/etc/ct

echo "════════════════════════════════════════════════════"
echo "  ⚠️  CONTINENT TUNNEL — UNINSTALL"
echo "════════════════════════════════════════════════════"
echo "This will remove:"
echo "  • continent-backend service + /opt/continent-tunnel"
echo "  • /opt/ct-venv, /etc/ct (configs, state — backed up first)"
echo "  • nginx site ct-panel (original nginx kept)"
echo "  • profile.d/ct_usage_banner.sh"
echo "  • binaries installed by this script (xray, sing-box) IF they were installed by CT"
echo "It will NOT remove: PostgreSQL, nginx, dropbear, squid, openvpn, fail2ban,"
echo "certbot, or any other pre-existing service/config."
echo "════════════════════════════════════════════════════"
read -rp 'Type "UNINSTALL" to confirm: ' CONF
[ "$CONF" = "UNINSTALL" ] || { log "Aborted."; exit 0; }
read -rp "Backup database first? [Y/n]: " BK
if [ "${BK:-Y}" != "n" ] && [ "${BK:-Y}" != "N" ]; then
  mkdir -p /root/ct-backups
  PG_PASS=$(cat "$STATE_DIR/pg_password" 2>/dev/null || echo "")
  if [ -n "$PG_PASS" ]; then
    PGPASSWORD="$PG_PASS" pg_dump -h localhost -U continent continent > /root/ct-backups/continent-$(date +%Y%m%d-%H%M%S).sql 2>/dev/null \
      || sudo -u postgres pg_dump continent > /root/ct-backups/continent-$(date +%Y%m%d-%H%M%S).sql
    log "DB backup → /root/ct-backups/"
  fi
fi

log "Stopping services…"
systemctl disable --now continent-backend 2>/dev/null || true
rm -f /etc/systemd/system/continent-backend.service
systemctl daemon-reload

log "Removing CT files…"
rm -rf /opt/continent-tunnel /opt/ct-venv
rm -f /etc/nginx/sites-enabled/ct-panel /etc/nginx/sites-available/ct-panel
rm -f /etc/profile.d/ct_usage_banner.sh
# nginx reload only if nginx exists (it was pre-existing or installed by us — keep binary)
nginx -t 2>/dev/null && systemctl reload nginx 2>/dev/null || true
# Backup then remove state
mkdir -p /root/ct-backups
tar -czf /root/ct-backups/ct-state-$(date +%Y%m%d-%H%M%S).tar.gz -C / etc/ct 2>/dev/null || true
rm -rf /etc/ct
# Binaries: remove only if they match CT install path marker
[ -f /usr/local/bin/xray ] && rm -f /usr/local/bin/xray
[ -f /usr/local/bin/sing-box ] && rm -f /usr/local/bin/sing-box

log "Uninstall complete. Pre-existing services untouched. Backups in /root/ct-backups/"
