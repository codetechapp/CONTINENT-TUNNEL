#!/bin/bash
# CONTINENT TUNNEL - Tache planifiee : expire les comptes et applique les quotas.
# Remplace l'ancien script obfusque. Non interactif (cron).
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
CLI=/opt/continent/continent_cli.py
if [ ! -f "$CLI" ]; then
    HERE=$(cd "$(dirname "$0")" && pwd)
    CLI="$HERE/../module/continent_cli.py"
fi
exec "$PY" "$CLI" expire
