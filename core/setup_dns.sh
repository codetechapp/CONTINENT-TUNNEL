#!/bin/bash
# CONTINENT TUNNEL - SlowDNS (dnstt) sur UDP 5300 + redirection DNS 53.
# Ne s'installe que si un NS domain est configure. N'echoue jamais l'installation.
set -u
export DEBIAN_FRONTEND=noninteractive
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"

NSDOMAIN=""
[ -f /etc/slowdns/nsdomain ] && NSDOMAIN=$(tr -d '\r\n' < /etc/slowdns/nsdomain)
[ -z "$NSDOMAIN" ] && [ -f /root/nsdomain ] && NSDOMAIN=$(tr -d '\r\n' < /root/nsdomain)
if [ -z "$NSDOMAIN" ]; then
    echo "[INFO] SlowDNS ignore : aucun NS domain configure."
    exit 0
fi

echo "[*] SlowDNS : NS domain ${NSDOMAIN}"
for p in curl wget git ca-certificates build-essential; do
    dpkg -s "$p" >/dev/null 2>&1 || { apt-get update -y -qq >/dev/null 2>&1 || true; apt-get install -y -qq "$p" || true; }
done

GO=/usr/local/go/bin/go
if [ ! -x "$GO" ]; then
    tmp=$(mktemp -d /tmp/go-install.XXXXXX)
    if wget -q -O "$tmp/go.tgz" "${SERVER_HOST}/module/external/go/go1.22.0.linux-amd64.tar.gz" && \
       wget -q -O "$tmp/go.sha256" "${SERVER_HOST}/module/external/go/go1.22.0.linux-amd64.tar.gz.sha256"; then
        exp=$(awk '{print $1}' "$tmp/go.sha256")
        got=$(sha256sum "$tmp/go.tgz" | awk '{print $1}')
        if [ "$exp" = "$got" ]; then
            tar -C /usr/local -xzf "$tmp/go.tgz" || true
        else
            echo "[WARN] SlowDNS : somme SHA-256 de Go incorrecte."
        fi
    else
        echo "[WARN] SlowDNS : Go non telecharge."
    fi
    rm -rf "$tmp"
fi
[ -x "$GO" ] || { echo "[WARN] SlowDNS ignore : Go indisponible."; systemctl disable --now dnstt >/dev/null 2>&1 || true; exit 0; }

mkdir -p /etc/slowdns
printf '%s\n' "$NSDOMAIN" > /etc/slowdns/nsdomain
printf '%s\n' "$NSDOMAIN" > /root/nsdomain
if [ ! -x /etc/slowdns/dns-server ]; then
    tmp=$(mktemp -d /tmp/dnstt-build.XXXXXX)
    if git clone --depth 1 https://www.bamsoftware.com/git/dnstt.git "$tmp/dnstt" >/dev/null 2>&1 && \
       ( cd "$tmp/dnstt/dnstt-server" && GOFLAGS=-mod=mod "$GO" build -o dnstt-server . ) >/dev/null 2>&1; then
        install -m 755 "$tmp/dnstt/dnstt-server" /etc/slowdns/dns-server
        echo "[OK] dnstt-server compile."
    else
        echo "[WARN] SlowDNS : compilation dnstt impossible (source ou reseau indisponible)."
    fi
    rm -rf "$tmp"
fi
if [ ! -x /etc/slowdns/dns-server ]; then
    systemctl disable --now dnstt >/dev/null 2>&1 || true
    echo "[WARN] SlowDNS laisse desactive (binaire absent)."
    exit 0
fi

if [ ! -f /etc/slowdns/server.key ] || [ ! -f /etc/slowdns/server.pub ]; then
    /etc/slowdns/dns-server -gen-key -privkey-file /etc/slowdns/server.key -pubkey-file /etc/slowdns/server.pub >/dev/null 2>&1 || true
fi

cat > /etc/systemd/system/dnstt.service <<EOF
[Unit]
Description=SlowDNS Service (dnstt)
After=network.target nss-lookup.target

[Service]
Type=simple
User=root
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ExecStart=/etc/slowdns/dns-server -udp :5300 -privkey-file /etc/slowdns/server.key ${NSDOMAIN} 127.0.0.1:22
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
EOF
grep -q '^#\?AllowTcpForwarding' /etc/ssh/sshd_config && sed -i 's/^#\?AllowTcpForwarding.*/AllowTcpForwarding yes/' /etc/ssh/sshd_config || echo 'AllowTcpForwarding yes' >> /etc/ssh/sshd_config

systemctl daemon-reload >/dev/null 2>&1 || true
systemctl enable dnstt >/dev/null 2>&1 || true
systemctl restart dnstt >/dev/null 2>&1 || true
sleep 1
if ! systemctl is-active --quiet dnstt; then
    echo "[WARN] dnstt n'a pas demarre. Dernieres lignes :"
    journalctl -u dnstt -n 5 --no-pager 2>/dev/null || true
    exit 0
fi

iface=$(ip route get 8.8.8.8 2>/dev/null | awk '/dev/ {print $5}' | head -1)
if [ -n "$iface" ]; then
    iptables -C INPUT -p udp --dport 5300 -j ACCEPT 2>/dev/null || iptables -I INPUT -p udp --dport 5300 -j ACCEPT 2>/dev/null || true
    iptables -t nat -C PREROUTING -i "$iface" -p udp --dport 53 -j REDIRECT --to-ports 5300 2>/dev/null || \
        iptables -t nat -I PREROUTING -i "$iface" -p udp --dport 53 -j REDIRECT --to-ports 5300 2>/dev/null || true
fi
iptables-save > /etc/iptables.up.rules 2>/dev/null || true
command -v netfilter-persistent >/dev/null 2>&1 && netfilter-persistent save >/dev/null 2>&1 || true
echo "[OK] SlowDNS (dnstt) actif sur UDP 5300."
