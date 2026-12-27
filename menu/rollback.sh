#!/bin/bash
# CONTINENT TUNNEL - Restaure la sauvegarde creee avant la derniere mise a jour.
clear
[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
export SERVER_HOST
BACKUP_DIR=/var/backups/continent
LN='\e[38;5;39m'
NC='\e[0m'
GR='\e[32m'
RD='\e[31m'

echo -e "${LN}┏━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓${NC}"
echo -e "${LN}┃${NC}         ROLLBACK  🜲 CONTINENT TUNNEL            ${LN}┃${NC}"
echo -e "${LN}┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛${NC}"

latest=$(ls -1t "$BACKUP_DIR"/backup-*.tar.gz 2>/dev/null | head -1)
if [ -z "$latest" ]; then
    echo -e "${RD}Aucune sauvegarde trouvee dans ${BACKUP_DIR}.${NC}"
    read -p "Appuyez sur Entree pour revenir... " _
    exit 1
fi

echo -e "${GR}Sauvegarde a restaurer : ${latest}${NC}"
read -p "Restaurer cette sauvegarde ? (yes/no) : " confirm
if [ "$confirm" != "yes" ] && [ "$confirm" != "y" ]; then
    echo "Rollback annule."
    read -p "Appuyez sur Entree pour revenir... " _
    exit 0
fi

if tar xzf "$latest" -C /; then
    systemctl restart continentpanel >/dev/null 2>&1
    systemctl restart continentbot >/dev/null 2>&1
    systemctl restart nginx >/dev/null 2>&1
    echo -e "${GR}Restauration terminee. Services redemarres.${NC}"
else
    echo -e "${RD}Echec de la restauration.${NC}"
fi
read -p "Appuyez sur Entree pour revenir... " _
