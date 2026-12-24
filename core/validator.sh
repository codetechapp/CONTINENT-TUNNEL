CONF_DIR="/etc/nginx"
: "${LOCAL_DIR:=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)}"
configure_nginx() {
echo "Installing nginx xray conf (local)..."
domain=$(cat /root/domain 2>/dev/null || cat /etc/xray/domain 2>/dev/null)
if [[ -f "${LOCAL_DIR}/module/nginx.conf" ]]; then
cp -f "${LOCAL_DIR}/module/nginx.conf" /etc/nginx/nginx.conf
else
echo "[WARN] module/nginx.conf absent du package local."
return 1
fi
sed -i "s/server_name \*\.xxxxxx;/server_name *.$domain;/" /etc/nginx/nginx.conf
sed -i "s/server_name xxxxxx;/server_name $domain;/" /etc/nginx/nginx.conf
sed -i "s#https://xxxxxx:2081/#https://$domain:2081/#" /etc/nginx/nginx.conf
chmod 644 /etc/nginx/nginx.conf
chown root:root /etc/nginx/nginx.conf
systemctl daemon-reload
}
if [[ ! -f /etc/nginx/nginx.conf ]]; then
configure_nginx
else
echo "[*] All config files already exist. Skipping download."
fi
