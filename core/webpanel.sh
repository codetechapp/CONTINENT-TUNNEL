#!/bin/bash
# core/webpanel.sh — installs the Continent Tunnel web panel: builds the
# Node/Express API (server/) and the React frontend (frontend/) from
# source, locally. npm install/build is the one online step involved
# (same category as acme.sh / xray-install — not part of the panel's
# own bundled code, which is all local).
#
# Access: plain http://<vps-ip>:<port>/ — no domain, no proxy, no secret
# path. The port can be changed later from the menu.
set -e
: "${LOCAL_DIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
log() { printf "[INFO] %s\n" "$*"; }

APP_DIR="/opt/ct-webpanel"
DATA_DIR="/etc/ct/webpanel-data"
CFG_DIR="/etc/ct/webpanel"

# Ports that are always reserved by this package's other protocols and
# must never be handed to the web panel, even if nothing is currently
# listening on them at install time (e.g. right after a fresh boot
# before every service has started).
RESERVED_PORTS="80 443 22 8888 8880 1194 2200 8000 3128 8080 5667 51820 53 7100 7200 7300 36712 2082 2083 2086 2087"

is_port_reserved() {
local p="$1"
for r in $RESERVED_PORTS; do
  [ "$p" == "$r" ] && return 0
done
return 1
}

is_port_free() {
local p="$1"
is_port_reserved "$p" && return 1
ss -lnt 2>/dev/null | grep -q ":${p} " && return 1
ss -lnu 2>/dev/null | grep -q ":${p} " && return 1
return 0
}

install_node_if_missing() {
if ! command -v node >/dev/null 2>&1; then
log "Installing Node.js (required by the web panel)..."
curl -fsSL https://deb.nodesource.com/setup_20.x 2>/dev/null | bash - >/dev/null 2>&1
apt-get install -y nodejs >/dev/null 2>&1
fi
if ! command -v node >/dev/null 2>&1; then
log "[ERROR] Node.js install failed, web panel will not be available."
exit 0
fi
}

deploy_app() {
mkdir -p "$APP_DIR" "$DATA_DIR" "$CFG_DIR"
rm -rf "${APP_DIR:?}"/server "${APP_DIR:?}"/frontend "${APP_DIR:?}"/public
cp -rf "${LOCAL_DIR}/module/webpanel/"* "$APP_DIR/"
}

build_backend() {
cd "$APP_DIR"
log "Installing web panel backend dependencies..."
npm install --omit=dev --no-audit --no-fund --loglevel=error >/tmp/ct-webpanel-npm.log 2>&1 || {
  log "[WARN] Backend npm install failed, see /tmp/ct-webpanel-npm.log."
  return 1
}
npm install --no-save typescript@5.3.3 --no-audit --no-fund --loglevel=error >>/tmp/ct-webpanel-npm.log 2>&1
log "Building web panel backend (tsc)..."
./node_modules/.bin/tsc >>/tmp/ct-webpanel-npm.log 2>&1 || {
  log "[WARN] Backend build failed, see /tmp/ct-webpanel-npm.log."
  return 1
}
return 0
}

build_frontend() {
cd "$APP_DIR/frontend"
log "Installing web panel frontend dependencies..."
npm install --no-audit --no-fund --loglevel=error >>/tmp/ct-webpanel-npm.log 2>&1 || {
  log "[WARN] Frontend npm install failed, see /tmp/ct-webpanel-npm.log."
  return 1
}
log "Building web panel frontend (vite)..."
npm run build >>/tmp/ct-webpanel-npm.log 2>&1 || {
  log "[WARN] Frontend build failed, see /tmp/ct-webpanel-npm.log."
  return 1
}
rm -rf "$APP_DIR/frontend/node_modules"
return 0
}

generate_config() {
if [ -f "$CFG_DIR/config.json" ]; then
  log "Web panel config already exists, keeping existing credentials/port."
  return 0
fi
local port=8443
for p in 8443 9091 9092 9093 9094; do
  is_port_free "$p" && { port=$p; break; }
done
local admin_user admin_pass jwt_secret
admin_user="admin_$(tr -dc 'a-z0-9' </dev/urandom | head -c 5)"
admin_pass=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 14)
jwt_secret=$(tr -dc 'A-Za-z0-9' </dev/urandom | head -c 48)
cat > "$CFG_DIR/config.json" <<EOF
{
  "port": $port,
  "admin_user": "$admin_user",
  "admin_password": "$admin_pass",
  "jwt_secret": "$jwt_secret"
}
EOF
chmod 600 "$CFG_DIR/config.json"
echo "$port" > "$CFG_DIR/port"
echo "$admin_user" > "$CFG_DIR/admin_user_plain"
echo "$admin_pass" > "$CFG_DIR/admin_pass_plain"
chmod 600 "$CFG_DIR/admin_pass_plain"
}

create_service() {
cat > /etc/systemd/system/ct-webpanel.service <<EOF
[Unit]
Description=Continent Tunnel Web Panel
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=${APP_DIR}
Environment=CT_CONFIG=${CFG_DIR}/config.json
Environment=CT_DB_DIR=${DATA_DIR}
Environment=XRAY_CONFIG=/etc/xray/config.json
ExecStart=/usr/bin/node ${APP_DIR}/dist/server/index.js
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable ct-webpanel.service >/dev/null 2>&1
systemctl restart ct-webpanel.service
}

setup_sync() {
cat > /usr/local/sbin/ct-webpanel-sync <<EOF
#!/bin/bash
[ -x /usr/bin/node ] && [ -f ${APP_DIR}/sync-accounts.js ] && \\
  CT_DB_DIR=${DATA_DIR} /usr/bin/node ${APP_DIR}/sync-accounts.js >/dev/null 2>&1
EOF
chmod +x /usr/local/sbin/ct-webpanel-sync
grep -q "ct-webpanel-sync" /etc/crontab || echo "*/5 * * * * root /usr/local/sbin/ct-webpanel-sync" >> /etc/crontab
/usr/local/sbin/ct-webpanel-sync
}

# Persisted standalone helper so the port can be changed later from the
# menu, even after the unzipped install folder is gone. Verifies the new
# port is genuinely free and never lets you pick a port this package
# always reserves for a protocol — it does not touch or stop anything to
# "free" a port, it only checks and refuses if it's reserved/in use.
setup_port_changer() {
cat > /usr/local/sbin/ct-webpanel-setport <<'SETPORTEOF'
#!/bin/bash
CFG_DIR="/etc/ct/webpanel"
RESERVED_PORTS="80 443 22 8888 8880 1194 2200 8000 3128 8080 5667 51820 53 7100 7200 7300 36712 2082 2083 2086 2087"
new_port="$1"
if [ -z "$new_port" ] || ! [[ "$new_port" =~ ^[0-9]+$ ]] || [ "$new_port" -lt 1 ] || [ "$new_port" -gt 65535 ]; then
  echo "Usage: ct-webpanel-setport <port_number>"
  exit 1
fi
for r in $RESERVED_PORTS; do
  if [ "$new_port" == "$r" ]; then
    echo "Port $new_port is reserved by another protocol in this install. Choose another."
    exit 1
  fi
done
if ss -lnt 2>/dev/null | grep -q ":${new_port} " || ss -lnu 2>/dev/null | grep -q ":${new_port} "; then
  echo "Port $new_port is currently in use by something else. Choose another."
  exit 1
fi
old_port=$(cat "$CFG_DIR/port" 2>/dev/null)
python3 - "$new_port" <<PYEOF
import json, sys
port = int(sys.argv[1])
with open('/etc/ct/webpanel/config.json') as f:
    cfg = json.load(f)
cfg['port'] = port
with open('/etc/ct/webpanel/config.json', 'w') as f:
    json.dump(cfg, f, indent=2)
PYEOF
echo "$new_port" > "$CFG_DIR/port"
systemctl restart ct-webpanel
sleep 1
if systemctl is-active --quiet ct-webpanel; then
  echo "Port changed successfully. New port: $new_port"
else
  echo "The panel failed to start on port $new_port. Reverting to the previous port ($old_port)."
  python3 - "$old_port" <<PYEOF
import json, sys
port = int(sys.argv[1])
with open('/etc/ct/webpanel/config.json') as f:
    cfg = json.load(f)
cfg['port'] = port
with open('/etc/ct/webpanel/config.json', 'w') as f:
    json.dump(cfg, f, indent=2)
PYEOF
  echo "$old_port" > "$CFG_DIR/port"
  systemctl restart ct-webpanel
fi
SETPORTEOF
chmod +x /usr/local/sbin/ct-webpanel-setport

cat > /usr/local/sbin/ct-webpanel-resetport << 'RESETEOF'
#!/bin/bash
CFG_DIR="/etc/ct/webpanel"
default_port=8443
for p in 8443 9091 9092 9093 9094; do
  if ! ss -lnt 2>/dev/null | grep -q ":$p " && ! ss -lnu 2>/dev/null | grep -q ":$p "; then
    default_port=$p
    break
  fi
done
python3 - "$default_port" <<PYEOF
import json, sys
port = int(sys.argv[1])
with open('/etc/ct/webpanel/config.json') as f:
    cfg = json.load(f)
cfg['port'] = port
with open('/etc/ct/webpanel/config.json', 'w') as f:
    json.dump(cfg, f, indent=2)
PYEOF
echo "$default_port" > "$CFG_DIR/port"
systemctl restart ct-webpanel
echo "Reset to default port: $default_port"
RESETEOF
chmod +x /usr/local/sbin/ct-webpanel-resetport
}

install_node_if_missing
deploy_app
backend_ok=0
frontend_ok=0
build_backend && backend_ok=1
build_frontend && frontend_ok=1

if [ "$backend_ok" -eq 1 ] && [ "$frontend_ok" -eq 1 ]; then
generate_config
create_service
setup_sync
setup_port_changer
port=$(cat "$CFG_DIR/port" 2>/dev/null || echo 8443)
domain=$(cat /etc/xray/domain 2>/dev/null)
if [ -n "$domain" ]; then
log "Web panel installed: https://${domain}/ (reverse proxy -> 127.0.0.1:${port})"
else
log "Web panel installed locally on 127.0.0.1:${port} — HTTPS requires a domain (see installer)"
fi
else
log "Web panel not installed (backend_ok=$backend_ok frontend_ok=$frontend_ok, see /tmp/ct-webpanel-npm.log)."
fi
