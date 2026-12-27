#!/bin/bash
# CONTINENT TUNNEL - ZIVPN (UDP 5667 + redirection 5660-5670). Idempotent.
set -u
export DEBIAN_FRONTEND=noninteractive
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"

mkdir -p /etc/zivpn
if [ ! -x /usr/local/bin/zivpn ]; then
    wget -q -O /usr/local/bin/zivpn "${SERVER_HOST}/module/external/zivpn/udp-zivpn-linux-amd64" || { echo "[WARN] zivpn non telecharge."; exit 0; }
    chmod +x /usr/local/bin/zivpn
fi
touch /etc/zivpn/user.txt
if [ ! -s /etc/zivpn/config.json ]; then
    wget -q -O /etc/zivpn/config.json "${SERVER_HOST}/module/zvpn.json" || echo "[WARN] zvpn.json introuvable."
fi
if [ ! -f /etc/zivpn/zivpn.key ] || [ ! -f /etc/zivpn/zivpn.crt ]; then
    openssl req -new -newkey rsa:4096 -days 3650 -nodes -x509 \
        -subj "/C=US/ST=California/L=Los Angeles/O=Example Corp/OU=IT Department/CN=zivpn" \
        -keyout /etc/zivpn/zivpn.key -out /etc/zivpn/zivpn.crt >/dev/null 2>&1 || true
fi
sysctl -w net.core.rmem_max=16777216 >/dev/null 2>&1 || true
sysctl -w net.core.wmem_max=16777216 >/dev/null 2>&1 || true

cat > /etc/systemd/system/zivpn.service <<'EOF'
[Unit]
Description=ZIVPN UDP VPN Server
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/etc/zivpn
ExecStart=/usr/local/bin/zivpn server -c /etc/zivpn/config.json
Restart=always
RestartSec=3
Environment=ZIVPN_LOG_LEVEL=info
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE CAP_NET_RAW
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
EOF

iface=$(ip -4 route ls 2>/dev/null | grep default | grep -Po '(?<=dev )(\S+)' | head -1)
if [ -n "$iface" ]; then
    iptables -t nat -C PREROUTING -i "$iface" -p udp --dport 5660:5670 -j DNAT --to-destination :5667 2>/dev/null || \
        iptables -t nat -A PREROUTING -i "$iface" -p udp --dport 5660:5670 -j DNAT --to-destination :5667 2>/dev/null || true
fi
iptables-save > /etc/iptables.up.rules 2>/dev/null || true
command -v netfilter-persistent >/dev/null 2>&1 && netfilter-persistent save >/dev/null 2>&1 || true

systemctl daemon-reload >/dev/null 2>&1 || true
systemctl enable zivpn >/dev/null 2>&1 || true
systemctl restart zivpn >/dev/null 2>&1 || true
sleep 1
if systemctl is-active --quiet zivpn; then
    echo "[OK] ZIVPN actif (UDP 5667)."
else
    echo "[WARN] ZIVPN n'est pas actif."
    journalctl -u zivpn -n 5 --no-pager 2>/dev/null || true
fi
