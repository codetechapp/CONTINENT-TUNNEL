#!/bin/bash
# CONTINENT TUNNEL - Ports, conflits et pare-feu.
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
if [ -f /opt/continent/console.py ]; then
    exec "$PY" /opt/continent/console.py --section ports
fi
HERE=$(cd "$(dirname "$0")" && pwd)
exec "$PY" "$HERE/console.py" --section ports
