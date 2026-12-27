#!/bin/bash
# CONTINENT TUNNEL - Rollback : code de la derniere mise a jour ou sauvegarde complete.
set -u
BACKUP_DIR=/var/backups/continent
CLI=/opt/continent/continent_cli.py
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)

echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - ROLLBACK ━━━━━━━━━━━━━━━━━━━━━━━┓"
echo "┃  [1] Restaurer le code d'avant la derniere mise a jour               ┃"
echo "┃  [2] Restaurer une sauvegarde complete (base + configuration)         ┃"
echo "┃  [0] Annuler                                                          ┃"
echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
read -r -p "  Choix : " choice || choice="0"

restart_stack() {
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl try-restart continentpanel >/dev/null 2>&1 || true
    systemctl is-enabled continentbot >/dev/null 2>&1 && systemctl try-restart continentbot >/dev/null 2>&1 || true
    systemctl try-restart xray >/dev/null 2>&1 || true
    nginx -t >/dev/null 2>&1 && (systemctl reload nginx >/dev/null 2>&1 || systemctl restart nginx >/dev/null 2>&1) || true
}

case "$choice" in
    1)
        latest=$(ls -1t "$BACKUP_DIR"/update-code-*.tar.gz 2>/dev/null | head -1)
        if [ -z "$latest" ]; then
            echo "Aucune sauvegarde de code trouvee."
            exit 1
        fi
        echo "Sauvegarde de code : $latest"
        read -r -p "Restaurer ce code ? (oui/non) : " c || c="non"
        [ "$c" = "oui" ] || [ "$c" = "o" ] || { echo "Annule."; exit 0; }
        if tar xzf "$latest" -C /; then
            if [ -f "$CLI" ]; then
                "$PY" "$CLI" init >/dev/null 2>&1 || true
                "$PY" "$CLI" apply >/dev/null 2>&1 || true
            fi
            restart_stack
            echo "Code precedent restaure."
        else
            echo "Echec de la restauration du code."
            exit 1
        fi
        ;;
    2)
        if [ ! -f "$CLI" ]; then
            echo "CLI introuvable : $CLI"
            exit 1
        fi
        "$PY" "$CLI" backup list
        read -r -p "  Nom de l'archive a restaurer (ex: backup-AAAAMMJJ-HHMMSS.tar.gz) : " name || name=""
        name=$(basename "$name")
        [ -n "$name" ] || exit 0
        read -r -s -p "  Phrase secrete si archive chiffree (vide sinon) : " pw
        echo ""
        read -r -p "  Confirmer la restauration de $name ? (oui/non) : " c || c="non"
        [ "$c" = "oui" ] || [ "$c" = "o" ] || exit 0
        if [ -n "$pw" ]; then
            "$PY" "$CLI" backup restore "$BACKUP_DIR/$name" --passphrase "$pw"
        else
            "$PY" "$CLI" backup restore "$BACKUP_DIR/$name"
        fi
        restart_stack
        ;;
    *)
        echo "Annule."
        ;;
esac
