#!/bin/bash
clear
: "${LOCAL_DIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
export UDP_DIR="/etc/udp-custom"
export SERVICE_FILE="/etc/systemd/system/udp-custom.service"
update_system() {
apt update -y && apt upgrade -y
apt install -y wget unzip
}
install_udp_custom() {
rm -rf "$UDP_DIR"
mkdir -p "$UDP_DIR"
# The udp-custom binary and its config only existed on the deleted repo
# and aren't bundled in this package - skip cleanly instead of writing a
# broken 0-byte "binary" and enabling a dead service.
if [[ ! -f "${LOCAL_DIR}/module/udp-custom-linux-amd64" || ! -f "${LOCAL_DIR}/module/udp_config.json" ]]; then
echo "[WARN] module/udp-custom-linux-amd64 and/or module/udp_config.json missing from the local package. UDP Custom not installed."
return 1
fi
cp -f "${LOCAL_DIR}/module/udp-custom-linux-amd64" "$UDP_DIR/udp-custom"
chmod +x "$UDP_DIR/udp-custom"
cp -f "${LOCAL_DIR}/module/udp_config.json" "$UDP_DIR/config.json"
chmod 644 "$UDP_DIR/config.json"
}
create_service() {
local exclude_arg=""
[ -n "$1" ] && exclude_arg="-exclude $1"
cat <<EOF > "$SERVICE_FILE"
[Unit]
Description=UDP Custom by ePro Dev. Team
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
}
start_service() {
systemctl daemon-reload
systemctl enable udp-custom &>/dev/null
systemctl restart udp-custom &>/dev/null
}
update_system
if install_udp_custom; then
create_service "$1"
start_service
fi
