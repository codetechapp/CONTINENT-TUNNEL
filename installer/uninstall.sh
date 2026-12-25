#!/usr/bin/env bash
# CONTINENT TUNNEL — clean uninstall (super-admin only, from terminal).
# Removes ONLY components this installer created. Never touches foreign resources.
set -uo pipefail
log(){ echo -e "\033[0;36m[CT]\033[0m $1"; }
fail(){ echo -e "\033[0;31m[CT[ERROR]\033[0m $1"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run as root (super-admin action)"
STATE_DIR=/etc/ct
INSTALLED_BY_CT=0
[ -f "$STATE_DIR/install.state" ] && INSTALLED_BY_CT=1   # captured BEFORE state removal

echo "════════════════════════════════════════════════════"
echo "  ⚠️  CONTINENT TUNNEL — UNINSTALL"
echo "════════════════════════════════════════════════════"
echo "This will remove:"
echo "  • continent-backend service + /opt/continent-tunnel + /opt/ct-venv"
echo "  • ws-dropbear service + /usr/local/bin/ws-dropbear (CT bridge)"
echo "  • xray service + /etc/xray/config.json IF installed by CT (marker check)"
echo "  • CT protocol locations in nginx (ct-panel site)"
echo "  • profile.d/ct_usage_banner.sh + /var/lib/ct"
echo "  • /etc/ct (configs, state — backed up first) + dropbear default restored"
echo "It will NOT remove: PostgreSQL, nginx, dropbear package, squid, openvpn,"
echo "fail2ban, certbot, or any other pre-existing service/config."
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

log "Stopping CT services…"
systemctl disable --now continent-backend 2>/dev/null || true
rm -f /etc/systemd/system/continent-backend.service
systemctl disable --now ws-dropbear 2>/dev/null || true
rm -f /etc/systemd/system/ws-dropbear.service /usr/local/bin/ws-dropbear
if [ "$INSTALLED_BY_CT" = "1" ]; then
  systemctl disable --now xray 2>/dev/null || true
  rm -f /etc/systemd/system/xray.service /etc/xray/config.json
  rm -f /usr/local/bin/xray /usr/local/bin/sing-box
  log "xray/sing-box removed (installed by CT)"
else
  log "xray/sing-box kept (not installed by this installer)"
fi
systemctl daemon-reload

log "Removing CT files…"
rm -rf /opt/continent-tunnel /opt/ct-venv
rm -f /etc/nginx/sites-enabled/ct-panel /etc/nginx/sites-available/ct-panel
rm -f /etc/profile.d/ct_usage_banner.sh
rm -rf /var/lib/ct
# Restore dropbear defaults if CT changed them (backup made at install time)
if [ -f "$STATE_DIR/dropbear.default.bak" ]; then
  cp -f "$STATE_DIR/dropbear.default.bak" /etc/default/dropbear
  systemctl restart dropbear 2>/dev/null || true
  log "dropbear defaults restored"
fi
# nginx reload only if nginx exists (it was pre-existing or installed by us — keep binary)
nginx -t 2>/dev/null && systemctl reload nginx 2>/dev/null || true
# Backup then remove state
mkdir -p /root/ct-backups
tar -czf /root/ct-backups/ct-state-$(date +%Y%m%d-%H%M%S).tar.gz -C / etc/ct 2>/dev/null || true
rm -rf /etc/ct

log "Uninstall complete. Pre-existing services untouched. Backups in /root/ct-backups/"
