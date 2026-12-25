#!/bin/bash
clear
export DEBIAN_FRONTEND=noninteractive
# Package root: LOCAL_DIR is inherited from pps.sh; fall back to self-detection
# if this script is ever run standalone (core/ is one level below package root).
: "${LOCAL_DIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
local_install() {
local rel="$1" dest="$2"
local src="${LOCAL_DIR}/${rel}"
if [[ -f "$src" ]]; then
cp -f "$src" "$dest"
return 0
else
log "[WARN] Fichier local absent : ${rel} (ignoré)"
return 1
fi
}
log() { printf "%b\n" "[INFO] $*"; }
err() { printf "%b\n" "[ERROR] $*" >&2; exit 1; }
apt_install() {
packages=("$@")
if [ ! -f /var/lib/apt/periodic/update-success-stamp ]; then
apt-get update -y
fi
apt-get install -y "${packages[@]}"
}
crontab_append_root() {
local entry="$1"
( crontab -l 2>/dev/null | grep -Fv "$entry"; echo "$entry" ) | crontab -
}
setup_environment() {
log "Gathering environment info"
MYIP=$(cat /etc/ct/ipv4 2>/dev/null); [[ "$MYIP" =~ ^[0-9]+(\.[0-9]+){3}$ ]] || MYIP=$(curl -4 -s --max-time 5 ifconfig.me 2>/dev/null); [ -z "$MYIP" ] && MYIP="0.0.0.0"
mkdir -p /etc/xray
log "Installing minimal firewall/time utilities"
apt_install iptables iptables-persistent curl wget
}
setup_ntp_chrony() {
log "Setting date/time and enabling chrony"
apt_install ntpdate chrony
ntpdate -u pool.ntp.org 2>/dev/null
if systemctl list-units --type=service --all | grep -q -E 'chrony|chronyd'; then
if systemctl list-unit-files | grep -q '^chrony.service'; then
systemctl enable --now chrony
systemctl restart chrony
elif systemctl list-unit-files | grep -q '^chronyd.service'; then
systemctl enable --now chronyd
systemctl restart chronyd
fi
fi
timedatectl set-timezone Asia/Kuala_Lumpur
}
install_dependencies() {
log "Installing build/runtime dependencies"
apt-get update -y
apt_install curl socat xz-utils wget apt-transport-https gnupg gnupg2 gnupg1 dnsutils lsb-release unzip pwgen openssl netcat-openbsd cron bash-completion zip
}
install_xray() {
log "Preparing directories for Xray..."
domainSock_dir="/run/xray"
[ -d "$domainSock_dir" ] || mkdir -p "$domainSock_dir"
chown www-data:www-data "$domainSock_dir"
mkdir -p /var/log/xray /etc/xray
chown -R www-data:www-data /var/log/xray
chmod 755 /var/log/xray
for f in access.log error.log access2.log error2.log; do
[ -f "/var/log/xray/$f" ] || touch "/var/log/xray/$f"
done
chown www-data:www-data /var/log/xray/*.log
log "Installing official Xray core..."
bash -c "$(curl -sL https://github.com/XTLS/Xray-install/raw/main/install-release.sh)" -- install -u www-data
log "Replacing official Xray with MOD v25.10.15.3..."
tmpzip="/tmp/Xray_core_mod.zip"
curl -sL -f "https://github.com/dotywrt/Xray-core-mod/releases/download/v25.10.15.3/Xray-linux-64-v25.10.15.3.zip" -o "$tmpzip"
unzip -oq "$tmpzip" -d /tmp || err "Failed to unzip MOD release."
mv -f /tmp/xray /usr/local/bin/xray
chmod +x /usr/local/bin/xray
rm -f "$tmpzip"
[ -x /usr/local/bin/xray ] || err "Xray binary not installed."
log "Xray installation completed."
}
generate_self_signed() {
log "Generating a self-signed fallback certificate for $domain"
mkdir -p /etc/xray
openssl req -new -x509 -days 3650 -nodes \
-subj "/C=MY/ST=Selangor/L=ShahAlam/O=ppstech/OU=xray/CN=${domain}" \
-out /etc/xray/xray.crt -keyout /etc/xray/xray.key >/dev/null 2>&1
}

install_ssl() {
if [[ -f /root/domain ]]; then
domain=$(cat /root/domain)
elif [[ -f /etc/xray/domain ]]; then
domain=$(cat /etc/xray/domain)
else
echo -e "${LN}┃${NC} Domain file not found!"
exit 1
fi

log "Checking that $domain resolves to this server before requesting a certificate"
local server_ip resolved_ip
server_ip=$(curl -4 -s --max-time 5 ifconfig.me 2>/dev/null || wget -4 -qO- --timeout=5 ipv4.icanhazip.com 2>/dev/null)
resolved_ip=$(getent ahosts "$domain" | awk '{print $1; exit}')
if [[ -z "$resolved_ip" || "$resolved_ip" != "$server_ip" ]]; then
log "[WARN] $domain resolves to '${resolved_ip:-none}', server IP is '$server_ip'. Let's Encrypt will most likely fail (DNS not propagated yet)."
fi

log "Freeing port 80 for standalone cert issuance"
systemctl stop nginx 2>/dev/null
systemctl stop xray 2>/dev/null
fuser -k 80/tcp 2>/dev/null
sleep 1

mkdir -p /root/.acme.sh
if [[ ! -x /root/.acme.sh/acme.sh ]]; then
curl -sS https://acme-install.netlify.app/acme.sh -o /root/.acme.sh/acme.sh
chmod +x /root/.acme.sh/acme.sh
fi
/root/.acme.sh/acme.sh --upgrade --auto-upgrade >/dev/null 2>&1
/root/.acme.sh/acme.sh --set-default-ca --server letsencrypt >/dev/null 2>&1

local issue_ok=0
if /root/.acme.sh/acme.sh --issue -d "$domain" --standalone -k ec-256 --force; then
issue_ok=1
else
log "[WARN] acme.sh --issue failed for $domain (port 80 blocked, DNS not propagated, or rate-limited)."
fi

if [[ "$issue_ok" -eq 1 ]]; then
if ~/.acme.sh/acme.sh --installcert -d "$domain" --fullchainpath /etc/xray/xray.crt --keypath /etc/xray/xray.key --ecc; then
log "SSL certificate issued and installed successfully for $domain."
else
log "[WARN] acme.sh --installcert failed, falling back to a self-signed certificate."
generate_self_signed
fi
else
generate_self_signed
fi

if [[ ! -s /etc/xray/xray.crt || ! -s /etc/xray/xray.key ]]; then
err "No certificate available (Let's Encrypt and self-signed both failed) - aborting."
fi

if local_install "module/ssl_renew.sh" "/usr/local/bin/ssl_renew.sh"; then
chmod +x /usr/local/bin/ssl_renew.sh
crontab_append_root "15 03 */3 * * /usr/local/bin/ssl_renew.sh"
fi
}
configure_xray() {
log "Installing Xray configuration and systemd unit from local package..."
mkdir -p /home/vps/public_html
local_install "module/config.json" "/etc/xray/config.json"
chmod 644 /etc/xray/config.json
chown root:root /etc/xray/config.json
local_install "module/xray.service" "/etc/systemd/system/xray.service"
# module/runn.service was never part of this package (only existed on the
# deleted repo) and no "runn" binary is shipped anywhere either, so there is
# nothing to install here. This used to silently leave a broken/missing
# runn.service which then made "systemctl enable --now xray nginx runn"
# fail as a whole - see restart_services() below for the fix.
if [[ ! -f "${LOCAL_DIR}/module/runn.service" ]]; then
log "[WARN] module/runn.service absent du package local, le service 'runn' ne sera pas installé."
fi
systemctl daemon-reload
rm -rf /etc/systemd/system/xray.service.d /etc/systemd/system/xray@.service
}
configure_nginx() {
log "Installing nginx xray conf from local package"
apt_install nginx
domain=$(cat /root/domain 2>/dev/null || cat /etc/xray/domain 2>/dev/null || err "Domain file not found!")
if ! local_install "module/nginx.conf" "/etc/nginx/nginx.conf"; then
err "module/nginx.conf missing from local package - cannot configure nginx."
fi
domain=$(cat /etc/xray/domain)
sed -i "s/__DOMAIN__/$domain/g" /etc/nginx/nginx.conf
chmod 644 /etc/nginx/nginx.conf
chown root:root /etc/nginx/nginx.conf
nginx -t || log "[WARN] 'nginx -t' reported a config error - check /etc/nginx/nginx.conf"
systemctl daemon-reload
}
restart_services() {
log "Enabling and restarting services"
systemctl daemon-reload
# Enable/restart each service individually: previously "runn" (a unit that
# is never actually installed - see configure_xray) was bundled into the
# same command as xray/nginx, so a single missing unit could make the
# whole line fail and leave xray/nginx not (re)started, showing as
# "off" in the status menu even though everything else worked fine.
for svc in xray nginx; do
if systemctl list-unit-files | grep -q "^${svc}.service"; then
systemctl enable "$svc" --now || log "[WARN] Failed to enable $svc"
systemctl restart "$svc" || log "[WARN] Failed to restart $svc"
else
log "[WARN] ${svc}.service not found, skipping"
fi
done
if systemctl list-unit-files | grep -q "^runn.service"; then
systemctl enable runn --now || log "[WARN] Failed to enable runn"
systemctl restart runn || log "[WARN] Failed to restart runn"
fi
}
finalize() {
[ -f /root/domain ] && mv /root/domain /etc/xray/
rm -f xray.sh
clear
}
main() {
setup_environment
setup_ntp_chrony
install_dependencies
install_xray
install_ssl
configure_xray
configure_nginx
restart_services
echo -e "●━━━━━━━━━━━━━━━━━━━━🜲PPS_TECH━━━━━━━━━━━━━━━━━━━━●"
log "XRAY Core Installed Successfully☑️."
echo -e "●━━━━━━━━━━━━━━━━━━━━🜲PPS_TECH━━━━━━━━━━━━━━━━━━━━●"
sleep 3
finalize
}
main
