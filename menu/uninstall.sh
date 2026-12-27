#!/bin/bash
# CONTINENT TUNNEL - Desinstallation limitee aux ressources du projet.
# Ne supprime jamais les fichiers personnels de /root (dont /root/*.sh),
# ne desinstalle pas les paquets systeme, ne touche pas a PATH/HOME/SHELL.
# Mode non interactif : uninstall --force (utilise par la licence expiree).
set -u

FORCE=0
[ "${1:-}" = "--force" ] && FORCE=1

if [ "$FORCE" != "1" ]; then
    echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - DESINSTALLATION ━━━━━━━━━━━━━━━━┓"
    echo "┃  Supprime uniquement les services, commandes et fichiers du projet.  ┃"
    echo "┃  Les fichiers /root/*.sh personnels et les paquets ne sont pas touches. ┃"
    echo "┃  Les sauvegardes /var/backups/continent sont conservees.              ┃"
    echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
    read -r -p "  Confirmer la desinstallation ? (oui/non) : " confirm || confirm="non"
    confirm=$(printf '%s' "$confirm" | tr '[:upper:]' '[:lower:]')
    if [ "$confirm" != "oui" ] && [ "$confirm" != "o" ] && [ "$confirm" != "yes" ] && [ "$confirm" != "y" ]; then
        echo "  Desinstallation annulee."
        exit 0
    fi
fi

echo "[*] Arret des services CONTINENT TUNNEL..."
for svc in continent-auto-update.timer continent-license.timer continent-auto-update.service continent-license.service \
           continentpanel continentbot xray nginx dropbear stunnel5 proxy edu runn squid openvpn ohp zivpn dnstt udp-custom \
           badvpn@7100 badvpn@7200 badvpn@7300; do
    if systemctl list-unit-files 2>/dev/null | grep -q "^${svc}\.\(service\|timer\)"; then
        systemctl disable --now "$svc" >/dev/null 2>&1 || true
    fi
done

echo "[*] Suppression des commandes du projet..."
for s in menu continent ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard \
         continent_bot_panel rollback update uninstall; do
    rm -f "/usr/local/sbin/$s"
done
rm -f /usr/local/sbin/update.new

echo "[*] Suppression des unites systemd et taches planifiees du projet..."
rm -f /etc/systemd/system/continentpanel.service /etc/systemd/system/continentbot.service \
      /etc/systemd/system/continentpanel.service.d/override.conf \
      /etc/systemd/system/continentbot.service.d/override.conf \
      /etc/systemd/system/continent-auto-update.service /etc/systemd/system/continent-auto-update.timer \
      /etc/systemd/system/continent-license.service /etc/systemd/system/continent-license.timer
rm -f /etc/systemd/system/timers.target.wants/continent-auto-update.timer \
      /etc/systemd/system/timers.target.wants/continent-license.timer
rm -f /etc/profile.d/continent-menu.sh
rm -f /usr/local/bin/xray-preprocess.sh /usr/local/bin/ssl_renew.sh
rm -f /etc/cron.d/continent /etc/cron.d/continent-expiry /etc/cron.d/continent-ssl
rm -f /etc/cron.d/re_otm /etc/cron.d/xp_otm
rm -f /home/re_otm
systemctl daemon-reload >/dev/null 2>&1 || true

echo "[*] Retrait des entrees cron du projet (sans toucher au reste)..."
if command -v crontab >/dev/null 2>&1; then
    cur=$(crontab -l 2>/dev/null || true)
    if printf '%s' "$cur" | grep -q '/usr/local/bin/ssl_renew.sh'; then
        printf '%s\n' "$cur" | grep -v '/usr/local/bin/ssl_renew.sh' | crontab - 2>/dev/null || true
    fi
fi

echo "[*] Suppression des fichiers du projet..."
rm -rf /opt/continent /opt/continent_panel /etc/continent /etc/continent_bot
rm -rf /etc/xray /etc/slowdns /etc/stunnel5
rm -f /root/domain /root/nsdomain /etc/version /usr/bin/badvpn-udpgw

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
if [ "$FORCE" != "1" ]; then
    read -r -p "  Redemarrer le VPS maintenant ? (oui/non) : " rb || rb="non"
    rb=$(printf '%s' "$rb" | tr '[:upper:]' '[:lower:]')
    if [ "$rb" = "oui" ] || [ "$rb" = "o" ]; then
        reboot
    fi
fi
exit 0
