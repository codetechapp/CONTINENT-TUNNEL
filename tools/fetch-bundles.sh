#!/usr/bin/env bash
# CONTINENT TUNNEL — run ONCE on a machine with internet (not on the VPS during install).
# Downloads protocol engine bundles (Xray, sing-box) into module/bin/ so the
# installer NEVER searches online for protocol files: everything is local.
# Usage: bash tools/fetch-bundles.sh
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p module/bin

fetch() { # fetch <url> <dest>
  echo "→ $2"
  curl -fsSL --retry 3 --connect-timeout 15 -o "$2" "$1"
  echo "  OK $(stat -c%s "$2") bytes"
}

echo "== Xray-core =="
XV=$(curl -fsSL https://api.github.com/repos/XTLS/Xray-core/releases/latest | grep -m1 '"tag_name"' | cut -d'"' -f4)
fetch "https://github.com/XTLS/Xray-core/releases/download/${XV}/Xray-linux-64.zip" module/bin/Xray-linux-64.zip
echo "$XV" > module/bin/xray.version

echo "== sing-box =="
SV=$(curl -fsSL https://api.github.com/repos/SagerNet/sing-box/releases/latest | grep -m1 '"tag_name"' | cut -d'"' -f4)
fetch "https://github.com/SagerNet/sing-box/releases/download/${SV}/sing-box-${SV#v}-linux-amd64.tar.gz" module/bin/sing-box.tar.gz
echo "$SV" > module/bin/sing-box.version

echo "== SHA256 =="
( cd module/bin && sha256sum Xray-linux-64.zip sing-box.tar.gz > SHA256SUMS && cat SHA256SUMS )

echo
echo "Done. Commit these files: git add module/bin && git commit -m 'bundles'"
echo "The VPS installer will now work fully offline for protocol files."
