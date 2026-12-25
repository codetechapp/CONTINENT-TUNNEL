#!/bin/bash
# ============================================================
#   CONTINENT TUNNEL — WireGuard installer (optional, manual only)
#   Based on the community angristan/wireguard-install script.
#
#   NOT part of the automatic pps.sh install: it downloads and runs an
#   external installer and asks a few interactive questions of its own
#   (client name, endpoint, DNS). IPv6 is kept disabled system-wide as
#   requested; WireGuard's own IPv6 support may be limited as a result.
# ============================================================
set -e
echo "[INFO] WireGuard is an optional manual install. IPv6 stays disabled"
echo "       system-wide; WireGuard will be configured IPv4-only."
mkdir -p /etc/ct/tools
curl -fsSL -o /etc/ct/tools/wireguard-install.sh \
  https://raw.githubusercontent.com/angristan/wireguard-install/master/wireguard-install.sh
chmod +x /etc/ct/tools/wireguard-install.sh
AUTO_INSTALL=y bash /etc/ct/tools/wireguard-install.sh
echo "[INFO] WireGuard installé. Gérez les clients via le menu 'wireguard'."

# The wireguard-install.sh script pulls in the "resolvconf" package,
# which on systemd-resolved systems (the default on most cloud Ubuntu
# images) can leave /etc/resolv.conf pointing nowhere - breaking DNS
# for every step that runs after WireGuard (this is what caused the
# "Temporary failure in name resolution" seen during pip install).
if systemctl is-active --quiet systemd-resolved 2>/dev/null; then
  ln -sf /run/systemd/resolve/stub-resolv.conf /etc/resolv.conf
  systemctl restart systemd-resolved
fi
