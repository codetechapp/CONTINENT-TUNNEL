#!/usr/bin/env bash
# CONTINENT TUNNEL — transactional installer (resume from last valid milestone).
# - License checked BEFORE domain BEFORE services
# - HTTPS: automatic certbot issuance + renewal (panel must be https)
# - All per-install info asked interactively (domain, super-admin, DB password generated)
# - Local bundles only (SHA256), no online protocol search
# - Idempotent: interrupted run resumes at last valid milestone; VPS protected (backups)
set -uo pipefail
STATE_DIR=/etc/ct
mkdir -p "$STATE_DIR" 2>/dev/null || { sudo mkdir -p "$STATE_DIR"; }
STATE=$STATE_DIR/install.state
touch "$STATE" 2>/dev/null || sudo touch "$STATE"

milestone() { echo "$1" | sudo tee -a "$STATE" >/dev/null; }
done_ms() { grep -qx "$1" "$STATE" 2>/dev/null; }
log() { echo -e "\033[0;36m[CT]\033[0m $1"; }
fail() { echo -e "\033[0;31m[CT][ERROR]\033[0m $1"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run as root"
cd "$(dirname "$0")/.."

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
  read -rp "License key (XXXXX-XXXXX-XXXXX-XXXXX-XXXXX): " KEY
  VPS_IP=$(curl -fsS --max-time 10 https://api.ipify.org || curl -fsS --max-time 10 https://ifconfig.me || echo "")
  [ -n "$VPS_IP" ] || fail "Cannot determine VPS public IP (network?)"
  RUNWAY_URL="https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/module/runway.json"
  RUNWAY=$(curl -fsSL --max-time 15 "$RUNWAY_URL") || fail "License server unreachable"
  echo "$RUNWAY" | python3 - "$KEY" "$VPS_IP" <<'PY' || fail "License rejected (key/IP/expiry)"
import json, sys, datetime
key, ip = sys.argv[1], sys.argv[2]
try: data = json.load(sys.stdin)
except Exception: sys.exit(1)
for e in data:
    if e.get("key") == key:
        if ip not in e.get("ips", []): print("IP not authorized:", ip); sys.exit(1)
        if e.get("expires", "9999") < datetime.date.today().isoformat(): print("expired"); sys.exit(1)
        sys.exit(0)
print("unknown key"); sys.exit(1)
PY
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
  read -rp "Domain for the panel (A record → this VPS): " DOMAIN
  [ -n "$DOMAIN" ] || fail "Domain required"
  VPS_IP=$(cat "$STATE_DIR/vps_ip")
  RES=""
  for i in 1 2 3 4 5; do
    RES=$(dig +short "$DOMAIN" @1.1.1.1 2>/dev/null | grep -E '^[0-9.]+$' | head -n1)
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
  apt-get update -y
  DEBIAN_FRONTEND=noninteractive apt-get install -y nginx dropbear stunnel4 squid \
    openvpn fail2ban postgresql python3 python3-pip python3-venv unzip curl jq \
    certbot python3-certbot-nginx dnsutils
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
  mkdir -p /usr/local/bin
  unzip -o -q module/bin/Xray-linux-64.zip -d /tmp/ct-xray && install -m755 /tmp/ct-xray/xray /usr/local/bin/xray
  tar -xzf module/bin/sing-box.tar.gz -C /tmp/ct-sb && install -m755 /tmp/ct-sb/sing-box-*/sing-box /usr/local/bin/sing-box
  rm -rf /tmp/ct-xray /tmp/ct-sb
  milestone m5_services
fi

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
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
    }
}
NGINX
  ln -sf /etc/nginx/sites-available/ct-panel /etc/nginx/sites-enabled/ct-panel
  nginx -t && systemctl reload nginx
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
    fail "certbot failed. HTTPS is NOT installed. Common causes: DNS not propagated, port 80 blocked by firewall/cloud security group. Fix and re-run — installation resumes at this milestone."
  fi
fi

# ── M7: Backend (PostgreSQL, password GENERATED not in repo) ──
if ! done_ms m7_backend; then
  log "Milestone 7: backend (PostgreSQL + FastAPI)"
  if [ ! -f "$STATE_DIR/pg_password" ]; then
    openssl rand -hex 16 | sudo tee "$STATE_DIR/pg_password" >/dev/null
    chmod 600 "$STATE_DIR/pg_password"
  fi
  PG_PASS=$(cat "$STATE_DIR/pg_password")
  sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='continent'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE ROLE continent LOGIN PASSWORD '$PG_PASS';"
  sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='continent'" | grep -q 1 || \
    sudo -u postgres createdb -O continent continent
  CT_PYTHON=$(cat "$STATE_DIR/python_bin" 2>/dev/null || echo python3)
  "$CT_PYTHON" -m venv /opt/ct-venv || fail "venv failed"
  /opt/ct-venv/bin/pip install -q -r backend/requirements.txt
  if [ ! -f "$STATE_DIR/secret_key" ]; then
    openssl rand -hex 32 | sudo tee "$STATE_DIR/secret_key" >/dev/null
    chmod 600 "$STATE_DIR/secret_key"
  fi
  install -m644 installer/continent-backend.service /etc/systemd/system/
  systemctl daemon-reload && systemctl enable --now continent-backend
  # Super-admin credentials asked HERE (never in repo)
  read -rp "Super-admin username (must contain @): " SA_USER
  read -rsp "Super-admin password (min 6): " SA_PASS; echo
  CT_DATABASE_URL="postgresql+psycopg2://continent:${PG_PASS}@localhost/continent" \
    /opt/ct-venv/bin/python - "$SA_USER" "$SA_PASS" <<'PY'
import sys; sys.path.insert(0, "backend")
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
  milestone m7_backend
fi

# ── M8: SSH usage banner (real data from backend) ─────────────
if ! done_ms m8_banner; then
  log "Milestone 8: SSH usage banner"
  cat > /etc/profile.d/ct_usage_banner.sh <<'BAN'
# CONTINENT TUNNEL — real usage banner (only for CT VPN accounts)
if [ -f /var/lib/ct/clients.db ] || [ -d /var/lib/ct ]; then
  _ct_user=$(whoami)
  _ct_line=$(curl -fsS --max-time 2 "http://127.0.0.1:8000/api/banner?user=${_ct_user}" 2>/dev/null)
  [ -n "$_ct_line" ] && printf '\n%s\n' "$_ct_line"
fi
BAN
  chmod 644 /etc/profile.d/ct_usage_banner.sh
  milestone m8_banner
fi

# ── M9: Verify ────────────────────────────────────────────────
log "Final verification"
systemctl is-active continent-backend >/dev/null || fail "backend not running"
curl -fsS http://127.0.0.1:8000/health >/dev/null || fail "backend health check failed"
DOMAIN=$(cat "$STATE_DIR/domain")
curl -fsSk "https://$DOMAIN/health" >/dev/null 2>&1 && log "HTTPS panel OK: https://$DOMAIN/" || log "WARN: https://$DOMAIN/health not reachable yet (check DNS/proxy)"
milestone m9_done
echo
echo "Installation complete."
echo "  Panel : https://$DOMAIN/"
echo "  Terminal: menu"
echo "Auto Script by 🜲 PPS_TECH 🜲"
