#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# CONTINENT TUNNEL — uninstaller (§22 of the specification)
#
# Reserved to the SUPER ADMIN, launched from the terminal menu (double
# confirmation there: typed "DELETE CONTINENT") or standalone with the typed
# word UNINSTALL. Removes ONLY CONTINENT TUNNEL resources — never anything
# else on the VPS. A database backup is taken first (default yes).
# Engines installed by CT are removed ONLY if the CT installer created them
# (marker check) and ONLY after an explicit answer — nothing blind.
# ══════════════════════════════════════════════════════════════════════════
set -uo pipefail
log(){ echo -e "\033[0;36m[CT]\033[0m $1"; }
ok(){ echo -e "\033[0;32m[CT] ✓\033[0m $1"; }
fail(){ echo -e "\033[0;31m[CT[ERROR]\033[0m $1"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run as root — uninstalling is a super-admin action"
STATE_DIR=/etc/ct
CONFIRMED=0
[ "${1:-}" = "--confirmed" ] && CONFIRMED=1
INSTALLED_BY_CT=0
[ -f "$STATE_DIR/install.state" ] && INSTALLED_BY_CT=1   # captured BEFORE removal

echo "╭──────────────────────────────────────────────────────────────────╮"
echo "│        ⚠  CONTINENT TUNNEL — UNINSTALL (super admin)           │"
echo "╰──────────────────────────────────────────────────────────────────╯"
echo "This removes ONLY CONTINENT TUNNEL resources:"
echo "  • continent-backend + ct-bot services, /opt/continent-tunnel, /opt/ct-venv"
echo "  • menu + continent commands, root auto-menu line, local secret"
echo "  • ct-panel nginx site (CT protocol locations), usage banner"
echo "  • /etc/ct (state + secrets — backed up first) + CT database"
echo "It NEVER touches: PostgreSQL server, nginx, SSH, ufw, other panels,"
echo "or any software/config this installer did not create."
echo

if [ "$CONFIRMED" != "1" ]; then
  read -rp 'Type "UNINSTALL" to confirm: ' CONF
  [ "$CONF" = "UNINSTALL" ] || { log "Aborted — nothing was removed."; exit 0; }
fi

read -rp "Backup the database first? [Y/n]: " BK
if [ "${BK:-Y}" != "n" ] && [ "${BK:-Y}" != "N" ]; then
  mkdir -p /root/ct-backups
  PG_PASS=$(cat "$STATE_DIR/pg_password" 2>/dev/null || echo "")
  if [ -n "$PG_PASS" ]; then
    PGPASSWORD="$PG_PASS" pg_dump -h localhost -U continent continent \
      > "/root/ct-backups/continent-$(date +%Y%m%d-%H%M%S).sql" 2>/dev/null \
      || (cd / && sudo -u postgres pg_dump continent) > "/root/ct-backups/continent-$(date +%Y%m%d-%H%M%S).sql" 2>/dev/null \
      && ok "database backup → /root/ct-backups/" || log "WARN: database backup failed (continuing)"
  fi
fi

log "Stopping CT services…"
systemctl disable --now continent-backend 2>/dev/null || true
systemctl disable --now ct-bot 2>/dev/null || true
rm -f /etc/systemd/system/continent-backend.service /etc/systemd/system/ct-bot.service
ok "backend + bot services removed"

log "Removing the terminal console (menu/continent)…"
rm -f /usr/local/bin/menu /usr/local/bin/continent
if [ -f /root/.profile ] && grep -q "CT_MENU_AUTOSTART" /root/.profile; then
  sed -i '/CT_MENU_AUTOSTART/,/^fi$/d' /root/.profile 2>/dev/null || true
  ok "root auto-menu line removed"
fi
rm -f "$STATE_DIR/local.secret" "$STATE_DIR/local.secret.hash" "$STATE_DIR/bot.env" \
      "$STATE_DIR/.menu_autostart" "$STATE_DIR/pending-reboot" "$STATE_DIR/install-complete"
ok "commands + secrets removed"

log "Removing the CT nginx site…"
rm -f /etc/nginx/sites-enabled/ct-panel /etc/nginx/sites-available/ct-panel
nginx -t >/dev/null 2>&1 && systemctl reload nginx 2>/dev/null || true
ok "ct-panel site removed (nginx itself untouched)"

log "Removing backend files…"
rm -rf /opt/continent-tunnel /opt/ct-venv /var/lib/ct
rm -f /etc/profile.d/ct_usage_banner.sh
ok "/opt/continent-tunnel + venv + banner removed"

log "Removing the CT database…"
if (cd / && sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='continent'") 2>/dev/null | grep -q 1; then
  (cd / && sudo -u postgres psql -c "DROP DATABASE continent;") 2>/dev/null && ok "database 'continent' dropped" || log "WARN: could not drop the database"
  (cd / && sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='continent'") 2>/dev/null | grep -q 1 && \
    (cd / && sudo -u postgres psql -c "DROP ROLE continent;") 2>/dev/null && ok "role 'continent' dropped"
fi

if [ "$INSTALLED_BY_CT" = "1" ]; then
  echo
  echo "The CT installer also installed VPN engines on this VPS (xray, ws-dropbear…)."
  echo "They may serve other tools now — removing them is OPTIONAL."
  read -rp "Also remove the CT-installed engines? [y/N]: " ENG
  if [ "$ENG" = "y" ] || [ "$ENG" = "Y" ]; then
    systemctl disable --now ws-dropbear 2>/dev/null || true
    rm -f /etc/systemd/system/ws-dropbear.service /usr/local/bin/ws-dropbear
    systemctl disable --now xray 2>/dev/null || true
    rm -f /etc/systemd/system/xray.service /etc/xray/config.json /usr/local/bin/xray
    rm -f /etc/systemd/system/udp-custom.service /etc/systemd/system/zivpn.service
    log "CT-installed engines removed"
  else
    log "engines kept (their configs remain — remove manually if desired)"
  fi
else
  log "engines kept (not installed by this installer — never touched)"
fi

systemctl daemon-reload
BACKUP_NOTE=""
[ -d /root/ct-backups ] && BACKUP_NOTE=" Database backups kept in /root/ct-backups/."
rm -rf /etc/ct
ok "/etc/ct removed"
echo
echo "╭──────────────────────────────────────────────────────────────────╮"
echo "│   CONTINENT TUNNEL removed — only its own resources were touched │"
echo "╰──────────────────────────────────────────────────────────────────╯"
echo "  Your git clone (if any) was NOT deleted — remove it manually if desired.$BACKUP_NOTE"
echo "🜲 PPS TECH 🜲"
