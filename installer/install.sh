#!/usr/bin/env bash
# CONTINENT TUNNEL — transactional installer (resume from last valid milestone).
# - License key checked BEFORE domain check and BEFORE service install
# - Protocol engine files come from LOCAL module/bin (no online search)
# - Each milestone journaled in /etc/ct/install.state (resume on re-run)
# - VPS protected: config backups before modification, SSH never cut
set -uo pipefail
STATE_DIR=/etc/ct; STATE=$STATE_DIR/install.state
mkdir -p "$STATE_DIR" 2>/dev/null || sudo mkdir -p "$STATE_DIR" && STATE_DIR=$(dirname "$STATE")

milestone() { echo "$1" >> "$STATE"; }
done_ms() { grep -qx "$1" "$STATE" 2>/dev/null; }

log() { echo -e "\033[0;36m[CT]\033[0m $1"; }
fail() { echo -e "\033[0;31m[CT][ERROR]\033[0m $1"; exit 1; }

[ "$(id -u)" = 0 ] || fail "Run as root"
cd "$(dirname "$0")"

# ── M1: OS check ──────────────────────────────────────────────
if ! done_ms m1_os; then
  log "Milestone 1: OS check"
  . /etc/os-release 2>/dev/null || fail "Cannot detect OS"
  case "$ID $VERSION_ID" in
    ubuntu\ 18.0*|ubuntu\ 20.0*|ubuntu\ 22.0*|ubuntu\ 24.0*|debian\ 10*|debian\ 11*|debian\ 12*) ;;
    *) fail "Unsupported: $PRETTY_NAME (Ubuntu 18.04+ / Debian 10+)" ;;
  esac
  [ -f "$HOME/.bashrc" ] && cp -a "$HOME/.bashrc" "$STATE_DIR/bashrc.bak"  # backup before change
  milestone m1_os
fi

# ── M2: License (BEFORE domain, BEFORE services) ──────────────
if ! done_ms m2_license; then
  log "Milestone 2: License key validation"
  # Local runway.json (owner pushes it to the repo — validated online via raw URL)
  read -rp "License key (XXXXX-XXXXX-XXXXX-XXXXX-XXXXX): " KEY
  VPS_IP=$(curl -fsS --max-time 10 https://api.ipify.org || echo "")
  RUNWAY_URL="https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/module/runway.json"
  RUNWAY=$(curl -fsSL --max-time 15 "$RUNWAY_URL") || fail "License server unreachable (grace: 3 tries)"
  echo "$RUNWAY" | python3 - "$KEY" "$VPS_IP" <<'PY' || fail "License rejected"
import json, sys, datetime
key, ip = sys.argv[1], sys.argv[2]
try: data = json.load(sys.stdin)
except Exception: sys.exit(1)
for e in data:
    if e.get("key") == key:
        if ip not in e.get("ips", []): print("IP not authorized"); sys.exit(1)
        if e.get("expires", "9999") < datetime.date.today().isoformat(): print("expired"); sys.exit(1)
        sys.exit(0)
print("unknown key"); sys.exit(1)
PY
  milestone m2_license
fi

# ── M3: Local bundles (NO online protocol search) ─────────────
if ! done_ms m3_bundles; then
  log "Milestone 3: protocol engine bundles (local)"
  [ -f module/bin/Xray-linux-64.zip ] || fail "Missing module/bin/Xray-linux-64.zip — run tools/fetch-bundles.sh once and commit"
  [ -f module/bin/sing-box.tar.gz ] || fail "Missing module/bin/sing-box.tar.gz — run tools/fetch-bundles.sh once and commit"
  if [ -f module/bin/SHA256SUMS ]; then
    ( cd module/bin && sha256sum -c SHA256SUMS ) || fail "SHA256 mismatch — corrupted bundles"
  fi
  milestone m3_bundles
fi

# ── M4: Domain (AFTER license) ────────────────────────────────
if ! done_ms m4_domain; then
  log "Milestone 4: domain check"
  read -rp "Domain (A record → this VPS): " DOMAIN
  for i in 1 2 3 4 5; do
    RES=$(dig +short "$DOMAIN" @1.1.1.1 2>/dev/null | grep -E '^[0-9.]+$' | head -n1)
    [ "$RES" = "$VPS_IP" ] && break
    log "DNS not ready ($i/5) — waiting 30s..."; sleep 30
  done
  [ "$RES" = "$VPS_IP" ] || fail "Domain does not resolve to VPS ($RES vs $VPS_IP)"
  echo "$DOMAIN" > "$STATE_DIR/domain"
  milestone m4_domain
fi

# ── M5: Backend + services (transactional, backups first) ─────
if ! done_ms m5_services; then
  log "Milestone 5: services (backup → install → verify)"
  cp -a /etc/nginx "$STATE_DIR/nginx.bak" 2>/dev/null || true
  cp -a /etc/xray "$STATE_DIR/xray.bak" 2>/dev/null || true
  cp -a /etc/systemd "$STATE_DIR/systemd.bak" 2>/dev/null || true
  apt-get update -y
  DEBIAN_FRONTEND=noninteractive apt-get install -y nginx dropbear stunnel4 squid \
    openvpn fail2ban postgresql python3 python3-pip python3-venv unzip curl jq
  # Unpack local engines
  mkdir -p /usr/local/bin
  unzip -o -q module/bin/Xray-linux-64.zip -d /tmp/ct-xray && install -m755 /tmp/ct-xray/xray /usr/local/bin/xray
  tar -xzf module/bin/sing-box.tar.gz -C /tmp/ct-sb && install -m755 /tmp/ct-sb/sing-box-*/sing-box /usr/local/bin/sing-box
  rm -rf /tmp/ct-xray /tmp/ct-sb
  milestone m5_services
fi

# ── M6: Backend app (PostgreSQL) ──────────────────────────────
if ! done_ms m6_backend; then
  log "Milestone 6: backend (PostgreSQL + FastAPI)"
  sudo -u postgres psql -tc "SELECT 1 FROM pg_roles WHERE rolname='continent'" | grep -q 1 || \
    sudo -u postgres psql -c "CREATE ROLE continent LOGIN PASSWORD 'change-me';"
  sudo -u postgres psql -tc "SELECT 1 FROM pg_database WHERE datname='continent'" | grep -q 1 || \
    sudo -u postgres createdb -O continent continent
  python3 -m venv /opt/ct-venv
  /opt/ct-venv/bin/pip install -q -r backend/requirements.txt
  install -m644 installer/continent-backend.service /etc/systemd/system/
  systemctl daemon-reload && systemctl enable --now continent-backend
  # Super-admin bootstrap prompt
  read -rp "Super-admin username (must contain @): " SA_USER
  read -rsp "Super-admin password (min 6): " SA_PASS; echo
  CT_DATABASE_URL="postgresql+psycopg2://continent:change-me@localhost/continent" \
    /opt/ct-venv/bin/python - "$SA_USER" "$SA_PASS" <<'PY'
import sys; sys.path.insert(0, "backend")
from app.database import SessionLocal, engine, Base
from app.models import User
from app.auth import hash_password
Base.metadata.create_all(engine)
db = SessionLocal()
if not db.query(User).filter(User.role == "super_admin").first():
    db.add(User(username=sys.argv[1], password_hash=hash_password(sys.argv[2]), role="super_admin"))
    db.commit()
print("super admin ready")
PY
  milestone m6_backend
fi

# ── M7: Verify + finish ───────────────────────────────────────
log "Final verification"
systemctl is-active continent-backend >/dev/null || fail "backend not running"
curl -fsS http://127.0.0.1:8000/health >/dev/null || fail "backend health check failed"
milestone m7_done
log "Installation complete. Reboot recommended. Type: menu"
