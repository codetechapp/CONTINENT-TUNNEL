#!/bin/bash
# CONTINENT TUNNEL - renouvellement des certificats TLS (acme.sh, standalone).
# nginx est arrete brievement pour liberer le port 80, puis redemarre.
set -u
A=/root/.acme.sh/acme.sh
LOG=/var/log/ssl_renew.log
[ -x "$A" ] || exit 0
systemctl stop nginx >/dev/null 2>&1 || true
"$A" --cron --home /root/.acme.sh >> "$LOG" 2>&1
systemctl start nginx >/dev/null 2>&1 || true
systemctl reload nginx >/dev/null 2>&1 || true
exit 0
