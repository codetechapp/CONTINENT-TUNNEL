#!/bin/bash
# CONTINENT TUNNEL - Comptes SSH / WS / ZIVPN / UDP.
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
if [ -f /opt/continent/console.py ]; then
    exec "$PY" /opt/continent/console.py --protocol ssh
fi
HERE=$(cd "$(dirname "$0")" && pwd)
exec "$PY" "$HERE/console.py" --protocol ssh
