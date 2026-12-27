#!/bin/bash
# CONTINENT TUNNEL - Comptes Trojan.
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
if [ -f /opt/continent/console.py ]; then
    exec "$PY" /opt/continent/console.py --protocol trojan
fi
HERE=$(cd "$(dirname "$0")" && pwd)
exec "$PY" "$HERE/console.py" --protocol trojan
