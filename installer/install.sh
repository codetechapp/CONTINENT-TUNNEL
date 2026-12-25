#!/usr/bin/env bash
# CONTINENT TUNNEL — transactional installer (resume from last valid milestone).
# - License checked BEFORE domain BEFORE services
# - HTTPS: automatic certbot issuance + renewal (panel must be https)
# - All per-install info asked interactively (domain, super-admin, DB password generated)
# - Local bundles only (SHA256), no online protocol search
# - Protocol engines REALLY wired: dropbear (8888 internal), ws-dropbear bridge
#   (127.0.0.1:8880), xray service (local binary), nginx locations /ssh /vless
#   /vmess /trws /ssws (+gRPC) injected into the certbot panel server — so
#   SSH Payload 80, SSH WS+TLS 443 and the Xray WS/gRPC paths are live.
# - Backend env written with the generated secrets (/etc/ct/backend.env, 600):
#   CT_DATABASE_URL, CT_SECRET_KEY, CT_JWT_SECRET, CT_PANEL_DOMAIN.
# - Idempotent: interrupted run resumes at last valid milestone; VPS protected (backups)
set -uo pipefail
STATE_DIR=/etc/ct
mkdir -p "$STATE_DIR" 2>/dev/null || { sudo mkdir -p "$STATE_DIR"; }
STATE=$STATE_DIR/install.state
touch "$STATE" 2>/dev/null || sudo touch "$STATE"

milestone() { echo "$1" | sudo tee -a "$STATE" >/dev/null; }
done_ms() { grep -qx "$1" "$STATE" 2>/dev/null; }
log() { echo -e "\033[0;36m[CT]\033[0m $1"; }
fail() { echo -e "\033[0;31m[CT[ERROR]\033[0m $1"; exit 1; }
export NEEDRESTART_MODE=l DEBIAN_FRONTEND=noninteractive

# ct_clean_input <raw> → strips ANSI escape sequences (arrow keys…), control
# chars and surrounding spaces. Real incident on the owner VPS (2026-12-25):
# arrow keys typed in the domain prompt inserted ^[[D sequences → the whole
# install died with a misleading "Domain required". Input is now sanitized
# and EVERY prompt re-asks instead of dying.
ct_clean_input() {
  printf '%s' "$1" | sed -E 's/\x1b\[[0-9;?]*[a-zA-Z]//g; s/[[:cntrl:]]//g; s/^[[:space:]]+//; s/[[:space:]]+$//'
}
log "Installing from: $(cd "$(dirname "$0")/.." && pwd)"

[ "$(id -u)" = 0 ] || fail "Run as root"
cd "$(dirname "$0")/.."
PKG_DIR="$(pwd)"
# shellcheck source=installer/preflight.sh
. "$PKG_DIR/installer/preflight.sh"

# ── Optional: --reset wipes EVERY trace of a previous CONTINENT TUNNEL attempt
# and then performs a fully fresh M1→M9 installation. Apt packages and foreign
# services (Docker, other panels…) are NEVER touched. Requires typing RESET.
if [ "${1:-}" = "--reset" ]; then
  echo "This removes every trace of a previous CONTINENT TUNNEL attempt:"
  echo "  - /etc/ct (install state, generated secrets, backups)"
  echo "  - our services: continent-backend, ws-dropbear, xray"
  echo "  - our nginx site ct-panel, /opt/continent-tunnel, /opt/ct-venv, /var/lib/ct"
  echo "  - our PostgreSQL database/role 'continent' (data inside it is destroyed)"
  echo "Apt packages and foreign services (Docker, etc.) are NOT touched."
  read -rp "Type RESET to start a from-zero installation: " CT_ANSWER
  [ "$CT_ANSWER" = "RESET" ] || fail "Reset cancelled — nothing was touched"
  systemctl disable --now continent-backend ws-dropbear xray >/dev/null 2>&1 || true
  rm -f /etc/systemd/system/continent-backend.service \
        /etc/systemd/system/ws-dropbear.service \
        /etc/systemd/system/xray.service
  systemctl daemon-reload >/dev/null 2>&1 || true
  [ -f /etc/ct/dropbear.default.bak ] && cp -f /etc/ct/dropbear.default.bak /etc/default/dropbear
  rm -f /etc/nginx/sites-enabled/ct-panel /etc/nginx/sites-available/ct-panel
  nginx -t >/dev/null 2>&1 && systemctl reload nginx >/dev/null 2>&1 || true
  if command -v psql >/dev/null 2>&1 && systemctl is-active postgresql >/dev/null 2>&1; then
    (cd / && sudo -u postgres psql -c "DROP DATABASE IF EXISTS continent;") >/dev/null 2>&1 || true
    (cd / && sudo -u postgres psql -c "DROP ROLE IF EXISTS continent;") >/dev/null 2>&1 || true
  fi
  rm -rf /etc/ct /opt/continent-tunnel /opt/ct-venv /var/lib/ct
  mkdir -p "$STATE_DIR" 2>/dev/null || sudo mkdir -p "$STATE_DIR"
  touch "$STATE" 2>/dev/null || sudo touch "$STATE"
  log "Previous attempt wiped — starting a from-zero installation."
fi

# ── Pre-flight: ports 80/443 must be FREE before we touch nginx ─────────────
# (real incident: a Docker container already held :80 → nginx could not start →
# certbot failed with a misleading "DNS/firewall" message. Detect and name the
# holder up front instead. Runs on EVERY invocation until HTTPS is configured,
# so a re-run after the user freed the port re-checks it.)
if ! done_ms m6_https; then
  ct_assert_ports_free 80 443 || fail "Free the port(s) listed above, then re-run: ./installer/install.sh (it resumes right here)"
fi

# ── M1: OS ────────────────────────────────────────────────────
if ! done_ms m1_os; then
  log "Milestone 1: OS check"
  . /etc/os-release 2>/dev/null || fail "Cannot detect OS"
  case "$ID $VERSION_ID" in
    ubuntu\ 18.0*|ubuntu\ 20.0*|ubuntu\ 22.0*|ubuntu\ 24.0*|debian\ 10*|debian\ 11*|debian\ 12*) ;;
    *) fail "Unsupported: $PRETTY_NAME (Ubuntu 18.04+ / Debian 10+)" ;;
  esac
  [ -f "$HOME/.bashrc" ] && cp -a "$HOME/.bashrc" "$STATE_DIR/bashrc.bak"
  milestone m1_os
fi

# ── M2: License (BEFORE everything else) ──────────────────────
if ! done_ms m2_license; then
  log "Milestone 2: License validation"
  KEY=""
  while :; do
    read -rp "License key (XXXXX-XXXXX-XXXXX-XXXXX-XXXXX): " RAW_KEY
    KEY=$(ct_clean_input "$RAW_KEY" | tr '[:lower:]' '[:upper:]')
    if [ -z "$KEY" ]; then
      echo "  Empty key — please type it again."
      continue
    fi
    break
  done
  VPS_IP=$(curl -fsS --max-time 10 https://api.ipify.org || curl -fsS --max-time 10 https://ifconfig.me || echo "")
  [ -n "$VPS_IP" ] || fail "Cannot determine VPS public IP (network?)"
  RUNWAY_URL="https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/module/runway.json"
  RUNWAY=$(curl -fsSL --max-time 15 "$RUNWAY_URL") || fail "License server unreachable"
  # NOTE: heredoc supplies the PROGRAM on stdin, so the runway data must travel
  # via a temp FILE (the previous `echo | python3 - <<PY` piped into a stdin
  # already consumed by the heredoc → empty read → licence ALWAYS rejected).
  RUNWAY_FILE=$(mktemp /tmp/ct-runway.XXXXXX)
  printf '%s' "$RUNWAY" > "$RUNWAY_FILE"
  python3 - "$KEY" "$VPS_IP" "$RUNWAY_FILE" <<'PY' || { rm -f "$RUNWAY_FILE"; fail "License rejected (key/IP/expiry)"; }
import json, sys, datetime
key, ip, path = sys.argv[1], sys.argv[2], sys.argv[3]
try: data = json.load(open(path))
except Exception: sys.exit(1)
for e in data:
    if e.get("key") == key:
        if ip not in e.get("ips", []): print("IP not authorized:", ip); sys.exit(1)
        if e.get("expires", "9999") < datetime.date.today().isoformat(): print("expired"); sys.exit(1)
        sys.exit(0)
print("unknown key"); sys.exit(1)
PY
  rm -f "$RUNWAY_FILE"
  echo "$VPS_IP" | sudo tee "$STATE_DIR/vps_ip" >/dev/null
  milestone m2_license
fi

# ── M3: Local bundles (SHA256) ────────────────────────────────
if ! done_ms m3_bundles; then
  log "Milestone 3: protocol engine bundles (local only)"
  [ -f module/bin/Xray-linux-64.zip ] || fail "Missing module/bin/Xray-linux-64.zip — run: bash tools/fetch-bundles.sh (then commit)"
  [ -f module/bin/sing-box.tar.gz ] || fail "Missing module/bin/sing-box.tar.gz — run: bash tools/fetch-bundles.sh (then commit)"
  if [ -f module/bin/SHA256SUMS ]; then
    ( cd module/bin && sha256sum -c SHA256SUMS ) || fail "SHA256 mismatch"
  fi
  milestone m3_bundles
fi

# ── M4: Domain (interactive, never in source) ─────────────────
if ! done_ms m4_domain; then
  log "Milestone 4: domain check"
  DOMAIN=""
  while :; do
    read -rp "Domain for the panel (A record → this VPS): " RAW_DOMAIN
    DOMAIN=$(ct_clean_input "$RAW_DOMAIN" | tr '[:upper:]' '[:lower:]')
    if [ -z "$DOMAIN" ]; then
      echo "  Empty domain — please type it again (example: panel.yourdomain.com)."
      continue
    fi
    if ! printf '%s' "$DOMAIN" | grep -Eq '^[a-z0-9]([a-z0-9.-]*[a-z0-9])?\.[a-z]{2,}$'; then
      echo "  '$DOMAIN' is not a valid domain name — please type it again."
      continue
    fi
    break
  done
  VPS_IP=$(cat "$STATE_DIR/vps_ip")
  RES=""
  for i in 1 2 3 4 5; do
    # getent works on every glibc system (dig/dnsutils is only installed later,
    # in M5 — using it here made the DNS check always fail on minimal images).
    RES=$(getent ahostsv4 "$DOMAIN" 2>/dev/null | awk '{print $1; exit}')
    if [ -z "$RES" ] && command -v dig >/dev/null 2>&1; then
      RES=$(dig +short "$DOMAIN" @1.1.1.1 2>/dev/null | grep -E '^[0-9.]+$' | head -n1)
    fi
    [ "$RES" = "$VPS_IP" ] && break
    log "DNS not ready ($i/5): '$RES' != '$VPS_IP' — waiting 30s..."
    sleep 30
  done
  [ "$RES" = "$VPS_IP" ] || fail "Domain $DOMAIN does not point to VPS ($RES vs $VPS_IP). Fix the A record and re-run."
  echo "$DOMAIN" | sudo tee "$STATE_DIR/domain" >/dev/null
  milestone m4_domain
fi

# ── M5: Services (backup → install → verify) ──────────────────
if ! done_ms m5_services; then
  log "Milestone 5: services"
  cp -a /etc/nginx "$STATE_DIR/nginx.bak" 2>/dev/null || true
  cp -a /etc/xray "$STATE_DIR/xray.bak" 2>/dev/null || true
  export DEBIAN_FRONTEND=noninteractive NEEDRESTART_MODE=a
  apt-get update -y || fail "apt-get update failed (network / broken sources.list)"
  apt-get install -y nginx dropbear stunnel4 squid \
    openvpn fail2ban postgresql python3 python3-pip python3-venv unzip curl jq \
    certbot python3-certbot-nginx dnsutils iproute2 \
    || fail "apt-get install failed — read the apt output above, fix, re-run"
  # Python >= 3.8 required (Ubuntu 18.04 ships 3.6, Debian 10 ships 3.7 → bootstrap uv)
  PYV=$(python3 -c 'import sys; print(sys.version_info[1])' 2>/dev/null || echo 0)
  PYMAJ=$(python3 -c 'import sys; print(sys.version_info[0])' 2>/dev/null || echo 0)
  if [ "$PYMAJ" -lt 3 ] || [ "$PYV" -lt 8 ]; then
    log "Python $PYMAJ.$PYV < 3.8 — bootstrapping managed Python (uv)"
    curl -LsSf https://astral.sh/uv/install.sh | sh || fail "uv install failed"
    export PATH="$HOME/.local/bin:$PATH"
    uv python install 3.12 || fail "managed Python install failed"
    UV_PY=$(uv python find 3.12) || fail "managed Python not found"
    ln -sf "$UV_PY" /usr/local/bin/python3-ct || true
    CT_PYTHON=/usr/local/bin/python3-ct
  else
    CT_PYTHON=python3
  fi
  echo "$CT_PYTHON" | sudo tee "$STATE_DIR/python_bin" >/dev/null
  ct_heal_engine_binaries "$PKG_DIR" || fail "xray/sing-box binaries could not be installed from module/bin (run: bash tools/fetch-bundles.sh)"
  milestone m5_services
fi

# ── M5b: engine binaries — runs on EVERY invocation ──────────────────────────
# Heals systems where a previous run marked m5 done while sing-box was actually
# never installed (the old code extracted into a non-existent /tmp/ct-sb and the
# failure was silent). Cheap when everything is already in place.
CT_BIN_DIR=/usr/local/bin ct_heal_engine_binaries "$PKG_DIR" \
  || fail "engine binaries xray/sing-box missing or broken and could not be repaired from module/bin"

# ── M6: HTTPS (certbot, automatic renewal) ────────────────────
if ! done_ms m6_https; then
  log "Milestone 6: HTTPS certificate (certbot)"
  DOMAIN=$(cat "$STATE_DIR/domain")
  # Prerequisites check: port 80 reachable + nginx serving
  systemctl is-active nginx >/dev/null 2>&1 || systemctl start nginx
  cat > /etc/nginx/sites-available/ct-panel <<NGINX
server {
    listen 80;
    server_name $DOMAIN;
    location /ssh {
        if (\$http_upgrade != "websocket") { return 404; }
        proxy_redirect off;
        proxy_pass http://127.0.0.1:8880;
        proxy_http_version 1.1;
        proxy_set_header Upgrade \$http_upgrade;
        proxy_set_header Connection \$connection_upgrade;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$proxy_add_x_forwarded_for;
    }
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
    }
}
NGINX
  ln -sf /etc/nginx/sites-available/ct-panel /etc/nginx/sites-enabled/ct-panel
  rm -f /etc/nginx/sites-enabled/default 2>/dev/null || true
  # $connection_upgrade must exist in http context (used by /ssh WS headers)
  if ! grep -q "map \$http_upgrade \$connection_upgrade" /etc/nginx/nginx.conf /etc/nginx/sites-available/ct-panel 2>/dev/null; then
    sed -i '1i map $http_upgrade $connection_upgrade { default upgrade; "" close; }' /etc/nginx/sites-available/ct-panel
  fi
  nginx -t || fail "nginx config invalid before certbot — fix and re-run"
  # nginx MUST actually be running before certbot: a bare `systemctl reload` on a
  # dead unit prints an error and continues (that is how a foreign service on :80
  # used to reach certbot and produce a misleading "DNS/firewall" failure).
  if ! systemctl is-active nginx >/dev/null 2>&1; then
    systemctl start nginx >/dev/null 2>&1 || true
  fi
  if ! systemctl is-active nginx >/dev/null 2>&1; then
    echo "[CT[ERROR] nginx is NOT running and could not be started."
    echo "  Most often this means another process holds port 80 or 443:"
    ct_port_occupants 80
    ct_port_occupants 443
    echo "  Inspect: ss -ltnp 'sport = :80'   and   journalctl -u nginx -n 20"
    fail "free the port / fix nginx, then re-run: ./installer/install.sh (it resumes at this milestone)"
  fi
  systemctl reload nginx || fail "nginx reload failed (journalctl -u nginx -n 20)"
  # Firewall: on VPS with ufw active, 80/443 MUST be opened or the Let's Encrypt
  # HTTP-01 challenge can never succeed (external traffic silently dropped).
  ct_open_firewall_for_panel \
    || fail "ufw is active but 80/443 could not be opened — run: ufw allow 80/tcp && ufw allow 443/tcp — then re-run"
  ct_ufw_is_active && log "Firewall ufw active: ports 80/tcp and 443/tcp opened (22/tcp allowed — no lockout)"
  if certbot --nginx -d "$DOMAIN" --non-interactive --agree-tos --register-unsafely-without-email 2>&1 | tee /tmp/certbot.log; then
    grep -q "Congratulations" /tmp/certbot.log || grep -qi "not yet renewed\|certificate not yet due" /tmp/certbot.log || {
      echo "--- certbot output ---"; cat /tmp/certbot.log
      fail "HTTPS certificate NOT obtained. Fix the issue above (usually DNS or port 80 blocked) and re-run. Panel HTTPS is NOT configured."
    }
    # Auto-renewal (certbot.timer is enabled by default; verify)
    systemctl enable --now certbot.timer >/dev/null 2>&1 || true
    certbot renew --dry-run >/dev/null 2>&1 || log "WARN: renewal dry-run failed — check certbot timers"
    milestone m6_https
    log "HTTPS OK for $DOMAIN (auto-renewal enabled)"
  else
    cat /tmp/certbot.log
    # Diagnose the REAL cause instead of always blaming DNS/firewall.
    if grep -qi "too many failed attempts\|rateLimited\|rate limit\|too many certificates" /tmp/certbot.log; then
      fail "Let's Encrypt temporarily limited attempts for $DOMAIN (previous failed tries). Wait 1 hour, then re-run ./installer/install.sh — it resumes exactly at this milestone. Do NOT retry in a loop."
    fi
    if ! systemctl is-active nginx >/dev/null 2>&1; then
      echo "[CT[ERROR] certbot failed because nginx cannot run — port 80/443 conflict:"
      ct_port_occupants 80
      ct_port_occupants 443
      fail "free the port(s) above (stop the service/container), then re-run: ./installer/install.sh"
    fi
    fail "certbot failed while nginx IS running. Usual causes: DNS not pointing here, or port 80 blocked by an external firewall / cloud security group. Check: getent ahostsv4 $DOMAIN and your provider's firewall, then re-run (installation resumes at this milestone)."
  fi
fi

# ── M6b: Protocol engines REALLY wired (local bundles only) ───
if ! done_ms m6b_protocols; then
  log "Milestone 6b: protocol engines (dropbear, ws-dropbear, xray, nginx wiring)"
  DOMAIN=$(cat "$STATE_DIR/domain")
  [ -x installer/nginx_wire.py ] || chmod +x installer/nginx_wire.py 2>/dev/null || true

  # 1) Dropbear — internal backend ONLY on 8888 (never announced to clients).
  #    Clients reach it exclusively through nginx /ssh on 80 (payload) and 443 (WSS).
  [ -f /etc/default/dropbear ] && [ ! -f "$STATE_DIR/dropbear.default.bak" ] && cp -f /etc/default/dropbear "$STATE_DIR/dropbear.default.bak"
  cat > /etc/default/dropbear <<DROP
NO_START=0
DROPBEAR_PORT=8888
DROPBEAR_EXTRA_ARGS=""
DROPBEAR_BANNER="/etc/issue.net"
DROPBEAR_RECEIVE_WINDOW=65536
DROP
  grep -qx "/bin/false" /etc/shells || echo "/bin/false" >> /etc/shells
  grep -qx "/usr/sbin/nologin" /etc/shells || echo "/usr/sbin/nologin" >> /etc/shells
  systemctl enable dropbear >/dev/null 2>&1
  systemctl restart dropbear || fail "dropbear failed to start"

  # 2) ws-dropbear bridge — 127.0.0.1:8880 → 127.0.0.1:8888 (local only, never public).
  install -m755 "$PKG_DIR/module/dropbear-ws.py" /usr/local/bin/ws-dropbear
  install -m644 "$PKG_DIR/module/service-wsdropbear" /etc/systemd/system/ws-dropbear.service
  systemctl daemon-reload
  systemctl enable --now ws-dropbear >/dev/null 2>&1 || true
  systemctl restart ws-dropbear || fail "ws-dropbear failed to start"

  # 3) Xray — local binary (M5) + local config (127.0.0.1 inbounds), systemd unit.
  mkdir -p /etc/xray /var/log/xray
  for f in access.log error.log; do touch "/var/log/xray/$f"; done
  install -m644 "$PKG_DIR/module/xray_config_full.json" /etc/xray/config.json
  if [ -f /etc/xray/xray.crt ] || [ -f /etc/letsencrypt/live/$DOMAIN/fullchain.pem ]; then
    : # TLS terminated by nginx (certbot certs); xray WS inbounds stay plain on 127.0.0.1
  fi
  cat > /etc/systemd/system/xray.service <<XRAY
[Unit]
Description=Xray Service (CONTINENT TUNNEL)
After=network.target nss-lookup.target

[Service]
User=root
ExecStart=/usr/local/bin/xray run -config /etc/xray/config.json
Restart=on-failure
RestartSec=3
LimitNOFILE=1000000

[Install]
WantedBy=multi-user.target
XRAY
  systemctl daemon-reload
  /usr/local/bin/xray run -test -config /etc/xray/config.json >/dev/null 2>&1 \
    || /usr/local/bin/xray test -config /etc/xray/config.json >/dev/null 2>&1 \
    || fail "xray config invalid (/etc/xray/config.json) — engine NOT started, fix and re-run"
  systemctl enable xray >/dev/null 2>&1
  systemctl restart xray || fail "xray failed to start"

  # 4) nginx: wire /ssh + /vless /vmess /trws /ssws (+gRPC) into every server block
  #    serving $DOMAIN (the certbot output), then verify and reload.
  python3 "$PKG_DIR/installer/nginx_wire.py" /etc/nginx/sites-available/ct-panel "$DOMAIN" \
    || fail "nginx protocol wiring failed"
  nginx -t || fail "nginx config invalid after wiring — fix and re-run"
  systemctl reload nginx || fail "nginx reload failed after protocol wiring (journalctl -u nginx -n 20)"

  # 5) Verify the engines are genuinely listening (no silent failure).
  for p in 8888 8880; do
    ss -ltn 2>/dev/null | grep -q ":$p " || fail "port $p not listening (dropbear/ws-dropbear NOT up)"
  done
  systemctl is-active xray >/dev/null || fail "xray not active"
  milestone m6b_protocols
  log "Protocol engines live: SSH payload :80, SSH WS+TLS :443, Xray WS/gRPC via nginx"
fi

# ── M7: Backend (PostgreSQL, password GENERATED not in repo) ──
if ! done_ms m7_backend; then
  log "Milestone 7: backend (PostgreSQL + FastAPI)"
  if [ ! -f "$STATE_DIR/pg_password" ]; then
    openssl rand -hex 16 | sudo tee "$STATE_DIR/pg_password" >/dev/null
    chmod 600 "$STATE_DIR/pg_password"
  fi
  if [ ! -f "$STATE_DIR/secret_key" ]; then
    openssl rand -hex 32 | sudo tee "$STATE_DIR/secret_key" >/dev/null
    chmod 600 "$STATE_DIR/secret_key"
  fi
  if [ ! -f "$STATE_DIR/jwt_secret" ]; then
    openssl rand -hex 32 | sudo tee "$STATE_DIR/jwt_secret" >/dev/null
    chmod 600 "$STATE_DIR/jwt_secret"
  fi
  PG_PASS=$(cat "$STATE_DIR/pg_password")
  DOMAIN=$(cat "$STATE_DIR/domain")
  # Self-healing: if the role already exists (leftover of a previous install whose
  # generated password file is gone), its password is RESET to the current one —
  # otherwise backend.env and PostgreSQL would never match again.
  # cd / first: postgres user cannot traverse /root → without this, psql prints
  # "could not change directory ... Permission denied" on every call (seen on
  # the owner VPS, 2026-12-25). Silent AND identical result.
  if (cd / && sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='continent'") | grep -q 1; then
    (cd / && sudo -u postgres psql -c "ALTER ROLE continent WITH LOGIN PASSWORD '$PG_PASS';") >/dev/null \
      || fail "cannot update PostgreSQL role password"
  else
    (cd / && sudo -u postgres psql -c "CREATE ROLE continent LOGIN PASSWORD '$PG_PASS';") || fail "cannot create PostgreSQL role"
  fi
  (cd / && sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='continent'") | grep -q 1 || \
    (cd / && sudo -u postgres createdb -O continent continent)
  CT_PYTHON=$(cat "$STATE_DIR/python_bin" 2>/dev/null || echo python3)
  "$CT_PYTHON" -m venv /opt/ct-venv || fail "venv failed"
  # The systemd unit runs from /opt/continent-tunnel/backend — the package must
  # live there (the git clone can be anywhere, e.g. /root/CONTINENT-TUNNEL).
  mkdir -p /opt/continent-tunnel
  cp -a "$PKG_DIR/backend" "$PKG_DIR/panel" /opt/continent-tunnel/ || fail "cannot copy backend/panel to /opt/continent-tunnel"
  [ -d "$PKG_DIR/terminal" ] && cp -a "$PKG_DIR/terminal" /opt/continent-tunnel/
  [ -d "$PKG_DIR/bot" ] && cp -a "$PKG_DIR/bot" /opt/continent-tunnel/
  [ -d "$PKG_DIR/tools" ] && cp -a "$PKG_DIR/tools" /opt/continent-tunnel/
  /opt/ct-venv/bin/pip install -q -r /opt/continent-tunnel/backend/requirements.txt || fail "pip install failed"

  # Backend environment: generated secrets, NEVER defaults ('change-me') in production.
  umask 077
  cat > "$STATE_DIR/backend.env" <<ENV
CT_DATABASE_URL=postgresql+psycopg2://continent:${PG_PASS}@localhost/continent
CT_SECRET_KEY=$(cat "$STATE_DIR/secret_key")
CT_JWT_SECRET=$(cat "$STATE_DIR/jwt_secret")
CT_PANEL_DOMAIN=$DOMAIN
ENV
  chmod 600 "$STATE_DIR/backend.env"
  umask 022

  install -m644 installer/continent-backend.service /etc/systemd/system/
  systemctl daemon-reload

  # Super-admin credentials asked HERE (never in repo) — validated, then created
  # BEFORE the service starts so the first request already has a real account.
  while :; do
    read -rp "Super-admin username (must contain @, e.g. boss@ct): " RAW_SA_USER
    SA_USER=$(ct_clean_input "$RAW_SA_USER")
    [[ "$SA_USER" == *@* && ${#SA_USER} -ge 4 ]] && break
    echo "  Invalid: username must contain '@' and be at least 4 characters — please type it again."
  done
  while :; do
    read -rsp "Super-admin password (min 6): " SA_PASS; echo
    [ ${#SA_PASS} -ge 6 ] && break
    echo "  Invalid: password must be at least 6 characters."
  done
  set -a; . "$STATE_DIR/backend.env"; set +a
  /opt/ct-venv/bin/python - "$SA_USER" "$SA_PASS" <<'PY' || fail "super-admin creation failed"
import sys; sys.path.insert(0, "/opt/continent-tunnel/backend")
from app.database import SessionLocal, engine, Base
from app.models import User
from app.auth import hash_password
Base.metadata.create_all(engine)
db = SessionLocal()
if not db.query(User).filter(User.role == "super_admin").first():
    u = User(username=sys.argv[1], password_hash=hash_password(sys.argv[2]), role="super_admin")
    db.add(u); db.commit()
print("super admin ready")
PY
  systemctl enable --now continent-backend || fail "backend service failed to start"

  # REAL verification: authenticated round-trip against PostgreSQL.
  # Real incident (owner VPS, 2026-12-25): a fixed "sleep 2" fired curl BEFORE
  # uvicorn was listening (~2-3s of imports) → "backend started but login failed"
  # on a perfectly healthy system. Now: poll /health until the server REALLY
  # answers (max 60s), then login with retries; a real failure shows the actual
  # server answer — never a swallowed error.
  READY=0
  for i in $(seq 1 60); do
    if curl -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then READY=1; break; fi
    sleep 1
  done
  [ "$READY" = "1" ] || fail "backend never answered on 127.0.0.1:8000 within 60s — run: journalctl -u continent-backend -n 50"
  LOGIN=""
  LOGIN_BODY=$(/opt/ct-venv/bin/python -c "import json,sys; print(json.dumps({'username': sys.argv[1], 'password': sys.argv[2]}))" "$SA_USER" "$SA_PASS")
  for i in 1 2 3; do
    LOGIN=$(curl -sS --max-time 10 -X POST http://127.0.0.1:8000/api/auth/login \
      -H 'Content-Type: application/json' \
      -d "$LOGIN_BODY" 2>&1) || true
    echo "$LOGIN" | grep -q "access_token" && break
    sleep 2
  done
  if ! echo "$LOGIN" | grep -q "access_token"; then
    echo "  Server answer was: $LOGIN"
    fail "backend is up but login failed — run these two commands and read them:  cat /etc/ct/backend.env   and   journalctl -u continent-backend -n 50"
  fi
  log "Backend verified: super-admin login OK against PostgreSQL"
  milestone m7_backend
fi

# ── M8: SSH usage banner (real data from backend) ─────────────
if ! done_ms m8_banner; then
  log "Milestone 8: SSH usage banner"
  mkdir -p /var/lib/ct
  cat > /etc/profile.d/ct_usage_banner.sh <<'BAN'
# CONTINENT TUNNEL — real usage banner (only for CT VPN accounts)
if [ -d /var/lib/ct ]; then
  _ct_user=$(whoami)
  _ct_line=$(curl -fsS --max-time 2 "http://127.0.0.1:8000/api/banner?user=${_ct_user}" 2>/dev/null)
  [ -n "$_ct_line" ] && printf '\n%s\n' "$_ct_line"
fi
BAN
  chmod 644 /etc/profile.d/ct_usage_banner.sh
  milestone m8_banner
fi

# ── M8b: Terminal console (menu/continent commands, root secret, ct-bot) ──
if ! done_ms m8b_terminal; then
  log "Milestone 8b: terminal console (menu + continent commands, root access, bot service)"
  # root local secret — 0600 root; only its sha256 is given to the backend (§15)
  if [ ! -f "$STATE_DIR/local.secret" ]; then
    umask 077
    openssl rand -hex 32 > "$STATE_DIR/local.secret"
    chmod 600 "$STATE_DIR/local.secret"
    umask 022
  fi
  # hash of the secret AS THE TERMINAL SENDS IT (no trailing newline) —
  # real VPS bug 2026-12-25: hashing the raw file (with \n) made the local
  # root login fail 100% of the time. Regenerated if missing or mismatched.
  _sec=$(tr -d '\n' < "$STATE_DIR/local.secret")
  _want=$(printf '%s' "$_sec" | sha256sum | awk '{print $1}')
  _have=$(tr -d '\n' < "$STATE_DIR/local.secret.hash" 2>/dev/null || true)
  if [ "$_want" != "$_have" ] \
     && [ "$(printf '%s\n' "$_sec" | sha256sum | awk '{print $1}')" != "$_have" ]; then
    umask 077; printf '%s' "$_want" > "$STATE_DIR/local.secret.hash"
    chmod 600 "$STATE_DIR/local.secret.hash"; umask 022
  fi
  # the backend service reads the hash through the environment
  grep -q CT_LOCAL_SECRET_HASH_FILE "$STATE_DIR/backend.env" 2>/dev/null || \
    echo "CT_LOCAL_SECRET_HASH_FILE=$STATE_DIR/local.secret.hash" >> "$STATE_DIR/backend.env"
  # commands: menu + continent (same real console, §3.1)
  cat > /usr/local/bin/menu <<'CMD'
#!/usr/bin/env bash
CT_HOME=/opt/continent-tunnel exec bash /opt/continent-tunnel/terminal/menu.sh "$@"
CMD
  cp /usr/local/bin/menu /usr/local/bin/continent
  chmod 755 /usr/local/bin/menu /usr/local/bin/continent
  # root opens the menu at login — interactive sessions ONLY, Linux protections
  # untouched (validated 'root_only' decision). Disable: rm /etc/ct/.menu_autostart
  touch "$STATE_DIR/.menu_autostart"
  if ! grep -q "CT_MENU_AUTOSTART" /root/.profile 2>/dev/null; then
    cat >> /root/.profile <<'AUTOSTART'
# CT_MENU_AUTOSTART — CONTINENT TUNNEL console (remove /etc/ct/.menu_autostart to disable)
if [ "$(id -u)" = "0" ] && [ -t 0 ] && [ -f /etc/ct/.menu_autostart ] && [ -z "${CT_MENU_RUNNING:-}" ]; then
  export CT_MENU_RUNNING=1
  /usr/local/bin/continent
fi
AUTOSTART
  fi
  # ct-bot service (installed, NOT started until configured from panel/terminal §11)
  cat > /etc/systemd/system/ct-bot.service <<'UNIT'
[Unit]
Description=CONTINENT TUNNEL Telegram bot
After=network.target continent-backend.service

[Service]
WorkingDirectory=/opt/continent-tunnel/bot
EnvironmentFile=-/etc/ct/bot.env
Environment=CT_API=http://127.0.0.1:8000
ExecStart=/opt/ct-venv/bin/python /opt/continent-tunnel/bot/ppsbot.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
UNIT
  systemctl daemon-reload
  /opt/ct-venv/bin/pip install -q "pyTelegramBotAPI==4.28.0" >/dev/null 2>&1 \
    && log "Telegram bot library installed (configure the bot from the panel/terminal)" \
    || log "WARN: pyTelegramBotAPI install failed — the bot will not start until 'pip install pyTelegramBotAPI' succeeds"
  systemctl restart continent-backend || fail "backend restart failed after terminal setup"
  # Type=simple: 'systemctl restart' returns BEFORE uvicorn is listening again
  # (~2-3s of imports) — wait until it really answers, same race as fixed in M7.
  READY=0
  for i in $(seq 1 60); do
    if curl -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then READY=1; break; fi
    sleep 1
  done
  [ "$READY" = "1" ] || fail "backend did not come back after restart — run: journalctl -u continent-backend -n 50"
  # REAL round-trip of the root terminal login (the \n hash bug of 2026-12-25
  # would otherwise survive an install reported as successful)
  _sec=$(tr -d '\n' < "$STATE_DIR/local.secret" 2>/dev/null || true)
  if [ -n "$_sec" ]; then
    RL=$(curl -sS --max-time 10 -X POST -H "X-CT-Local-Secret: $_sec" http://127.0.0.1:8000/api/system/root-login 2>&1) || true
    if echo "$RL" | grep -q "access_token"; then
      log "Root terminal login OK — the console opens without any password"
    else
      echo "  Server answer was: $RL"
      fail "root terminal login refused — run: cat /etc/ct/local.secret.hash ; journalctl -u continent-backend -n 30"
    fi
  fi
  # bot service secret — initialized HERE so the user NEVER has to press a
  # mysterious 'init' button (their words: "what to do first, token or ids?")
  if [ ! -f "$STATE_DIR/bot.env" ] || ! grep -q "^CT_BOT_SECRET=" "$STATE_DIR/bot.env" 2>/dev/null; then
    BOT_SECRET=$(openssl rand -hex 24)
    umask 077; printf 'CT_BOT_SECRET=%s\n' "$BOT_SECRET" > "$STATE_DIR/bot.env"; chmod 600 "$STATE_DIR/bot.env"; umask 022
    (cd /opt/continent-tunnel/backend && /opt/ct-venv/bin/python - "$BOT_SECRET" <<'PYBOT'
import sys, hashlib
from app.database import SessionLocal
from app.services.bot_service import get_bot_settings
db = SessionLocal(); s = get_bot_settings(db)
if not s.secret_hash:
    s.secret_hash = hashlib.sha256(sys.argv[1].encode()).hexdigest(); db.commit()
    print("bot secret registered")
else:
    print("bot secret already registered — env file only")
PYBOT
    ) && log "Telegram bot: service secret configured automatically — you only add the TOKEN (panel → Telegram bot)"
  fi
  milestone m8b_terminal
fi

# ── M9: Verify ────────────────────────────────────────────────
log "Final verification"
# Automatic diagnostics on failure — the user should NEVER have to guess a
# command: if the backend is unhealthy we print the journal right here.
ct_backend_unhealthy() {
  echo "  ---- systemctl status continent-backend ----"
  systemctl status continent-backend --no-pager -l 2>&1 | tail -15 || true
  echo "  ---- journal (last 30 lines) ----"
  journalctl -u continent-backend -n 30 --no-pager 2>&1 || true
  fail "$1"
}
# Wait until the backend REALLY answers (never a bare one-shot curl: on the
# owner VPS 2026-12-25 the final check fired while uvicorn was restarting →
# 'Connection refused' on a perfectly healthy system).
READY=0
for i in $(seq 1 60); do
  if curl -fsS --max-time 2 http://127.0.0.1:8000/health >/dev/null 2>&1; then READY=1; break; fi
  sleep 1
done
[ "$READY" = "1" ] || ct_backend_unhealthy "backend not answering on 127.0.0.1:8000 (diagnostics above)"
systemctl is-active continent-backend >/dev/null || ct_backend_unhealthy "backend service not active (diagnostics above)"
systemctl is-active dropbear >/dev/null || fail "dropbear not running — run: journalctl -u dropbear -n 30"
systemctl is-active ws-dropbear >/dev/null || fail "ws-dropbear not running — run: journalctl -u ws-dropbear -n 30"
systemctl is-active xray >/dev/null || fail "xray not running — run: journalctl -u xray -n 30"
nginx -t >/dev/null 2>&1 || fail "nginx config invalid — run: nginx -t"
DOMAIN=$(cat "$STATE_DIR/domain")
# certbot produces either one server block (80+443 together) or two — nginx_wire
# wires every SERVING block, so 1 location /ssh per serving block is correct (1 or 2).
SSH_LOCS=$(grep -c "location /ssh" /etc/nginx/sites-available/ct-panel 2>/dev/null || echo 0)
[ "$SSH_LOCS" -ge 1 ] || fail "nginx /ssh missing (found $SSH_LOCS) — SSH Payload/WS would NOT work"
ss -ltn 2>/dev/null | grep -q ":443 " || fail "nothing listening on 443 (TLS panel + SSH WSS would NOT work)"
curl -fsSk "https://$DOMAIN/health" >/dev/null 2>&1 && log "HTTPS panel OK: https://$DOMAIN/" || log "WARN: https://$DOMAIN/health not reachable yet (check DNS/proxy)"

# ── Milestone 6b: VLESS Reality on 443 (owner-validated chantier) ────────────
log "Milestone 6b/9: VLESS Reality on 443 — Xray inbound + internal nginx fallback…"
if ! python3 "$PKG_DIR/installer/xray_reality_setup.py" "$DOMAIN"; then
  fail "Reality setup failed — engine/nginx configs restored from backup (see message above)"
fi
log "VLESS Reality active on 443 — panel HTTPS and WS/gRPC paths preserved through the fallback"
milestone m9_done

# last belt-and-braces: everything must STILL answer right before the success banner
sleep 2
curl -fsS --max-time 5 http://127.0.0.1:8000/health >/dev/null 2>&1 \
  || ct_backend_unhealthy "backend stopped answering at the very end (diagnostics above)"
curl -fsSk --max-time 5 "https://$DOMAIN/health" >/dev/null 2>&1 \
  || log "WARN: https://$DOMAIN/health did not answer once — check DNS/proxy, panel may still be fine"

# ── M10: required reboot, prepared and verified (§13) ────────────────────────
touch "$STATE_DIR/install-complete" "$STATE_DIR/pending-reboot"
echo
echo "╭──────────────────────────────────────────────────────────────────╮"
echo "│                  INSTALLATION COMPLETE — 🜲 PPS TECH 🜲            │"
echo "╰──────────────────────────────────────────────────────────────────╯"
echo "  Panel   : https://$DOMAIN/"
echo "  Terminal : menu  (or: continent) — root opens it automatically"
echo "  SSH      : direct 22 · payload 80 · WS+TLS 443 (nginx /ssh → ws-dropbear → dropbear)"
echo "  Bot      : configure from the panel (Bot Telegram) or terminal (D)"
echo
if [ "${1:-}" = "--no-reboot" ] || [ "${CT_NO_REBOOT:-0}" = "1" ]; then
  echo "  ⚠ REQUIRED REBOOT postponed (--no-reboot): run 'reboot' as soon as possible."
else
  echo "  ⚠ A REBOOT IS REQUIRED to finish the initial installation."
  echo "    The VPS will reboot in 1 minute. Cancel with: shutdown -c"
  echo "    After the reboot, log in as root: the menu opens and verifies the services."
  shutdown -r +1 "CONTINENT TUNNEL — required installation reboot"
fi
echo "🜲 PPS TECH 🜲"
