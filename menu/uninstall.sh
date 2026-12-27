#!/bin/bash
# CONTINENT TUNNEL - Desinstallation limitee aux ressources du projet.
# Ne supprime jamais les fichiers personnels de /root (dont /root/*.sh),
# ne desinstalle pas les paquets systeme, ne touche pas a PATH/HOME/SHELL.
set -u

echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - DESINSTALLATION ━━━━━━━━━━━━━━━━┓"
echo "┃  Supprime uniquement les services, commandes et fichiers du projet.  ┃"
echo "┃  Les fichiers /root/*.sh personnels et les paquets ne sont pas touches. ┃"
echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
read -r -p "  Confirmer la desinstallation ? (oui/non) : " confirm
confirm=$(printf '%s' "$confirm" | tr '[:upper:]' '[:lower:]')
if [ "$confirm" != "oui" ] && [ "$confirm" != "o" ] && [ "$confirm" != "yes" ] && [ "$confirm" != "y" ]; then
    echo "  Desinstallation annulee."
    exit 0
fi

echo "[*] Arret des services CONTINENT TUNNEL..."
for svc in continentpanel continentbot xray nginx dropbear stunnel5 proxy edu runn squid openvpn ohp zivpn dnstt udp-custom badvpn@7100 badvpn@7200 badvpn@7300; do
    if systemctl list-unit-files 2>/dev/null | grep -q "^${svc}\.service"; then
        systemctl disable --now "$svc" >/dev/null 2>&1 || true
    fi
done

echo "[*] Suppression des commandes du projet..."
for s in menu continent ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard continent_bot_panel rollback update uninstall; do
    rm -f "/usr/local/sbin/$s"
done

echo "[*] Suppression des unites systemd du projet..."
rm -f /etc/systemd/system/continentpanel.service /etc/systemd/system/continentbot.service \
      /etc/systemd/system/continentpanel.service.d/override.conf \
      /etc/systemd/system/continentbot.service.d/override.conf
systemctl daemon-reload >/dev/null 2>&1 || true

echo "[*] Suppression des fichiers du projet..."
rm -rf /opt/continent /opt/continent_panel /etc/continent /etc/continent_bot
rm -rf /etc/xray /etc/slowdns /etc/stunnel5
rm -f /root/domain /root/nsdomain /etc/version /usr/bin/badvpn-udpgw
rm -f /etc/cron.d/continent /etc/cron.d/continent-expiry

echo "[*] Retrait des entrees cron du projet (sans toucher au reste)..."
if [ -f /etc/crontab ]; then
    sed -i '/\/usr\/local\/sbin\/expiry/d; /\/usr\/local\/sbin\/log/d' /etc/crontab
fi

echo "[*] Restauration de la configuration nginx..."
if [ -f /etc/nginx/nginx.conf.bak-continent ]; then
    mv -f /etc/nginx/nginx.conf.bak-continent /etc/nginx/nginx.conf
elif [ -f /etc/nginx/nginx.conf ]; then
    sed -i '/continent_routes.conf/d' /etc/nginx/nginx.conf
fi
rm -f /etc/nginx/conf.d/continent_routes.conf

echo "┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓"
echo "┃  Desinstallation terminee. /root/*.sh et vos donnees personnelles    ┃"
echo "┃  n'ont pas ete supprimes. Sauvegardes conservees dans /var/backups/continent. ┃"
echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
read -r -p "  Redemarrer le VPS maintenant ? (oui/non) : " rb
rb=$(printf '%s' "$rb" | tr '[:upper:]' '[:lower:]')
if [ "$rb" = "oui" ] || [ "$rb" = "o" ]; then
    reboot
fi
