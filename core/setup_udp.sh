#!/bin/bash
# CONTINENT TUNNEL - UDP Custom (badVPN UDP gateway). Idempotent et non destructif.
set -u
export DEBIAN_FRONTEND=noninteractive
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
UDP_DIR="/etc/udp-custom"
SERVICE_FILE="/etc/systemd/system/udp-custom.service"

for p in wget unzip; do
    dpkg -s "$p" >/dev/null 2>&1 || { apt-get update -y -qq >/dev/null 2>&1 || true; apt-get install -y -qq "$p" || true; }
done

mkdir -p "$UDP_DIR"
UDP_SHA="2a1b5584c7947feb5a02e847e09795751024f63ce7137a353c2b9c2a4282d636"
tmp_bin=$(mktemp /tmp/udp-custom.XXXXXX)
if wget -q --timeout=30 --tries=3 -O "$tmp_bin" "${SERVER_HOST}/module/udp-custom-linux-amd64"; then
    chmod 755 "$tmp_bin"
    got=$(sha256sum "$tmp_bin" 2>/dev/null | awk '{print $1}')
    if [ -s "$tmp_bin" ] && [ "$got" = "$UDP_SHA" ]; then
        install -m 755 "$tmp_bin" "$UDP_DIR/udp-custom"
    elif [ -x "$UDP_DIR/udp-custom" ]; then
        echo "[WARN] Somme SHA-256 udp-custom incorrecte ($got) : binaire existant conserve."
    else
        echo "[WARN] Somme SHA-256 udp-custom incorrecte ($got)."
    fi
else
    echo "[WARN] Telechargement udp-custom impossible."
fi
rm -f "$tmp_bin"

if [ ! -s "$UDP_DIR/config.json" ]; then
    wget -q -O "$UDP_DIR/config.json" "${SERVER_HOST}/module/udp_config.json" || echo "[WARN] udp_config.json introuvable."
fi
chmod 644 "$UDP_DIR/config.json" 2>/dev/null || true

exclude_arg=""
[ -n "${1:-}" ] && exclude_arg="-exclude $1"
cat > "$SERVICE_FILE" <<EOF
[Unit]
Description=UDP Custom by ePro Dev. Team
After=network.target

[Service]
User=root
Type=simple
ExecStart=$UDP_DIR/udp-custom server $exclude_arg
WorkingDirectory=$UDP_DIR
Restart=always
RestartSec=2s

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload >/dev/null 2>&1 || true
systemctl enable udp-custom >/dev/null 2>&1 || true
systemctl restart udp-custom >/dev/null 2>&1 || true
sleep 2
if systemctl is-active --quiet udp-custom; then
    echo "[OK] udp-custom actif."
else
    echo "[WARN] udp-custom n'est pas actif. Dernieres lignes du journal :"
    journalctl -u udp-custom -n 5 --no-pager 2>/dev/null || true
fi
