#!/usr/bin/env bash
# CONTINENT TUNNEL — run ONCE on a machine with internet (not on the VPS during install).
# Downloads protocol engine bundles (Xray, sing-box) into module/bin/ so the
# installer NEVER searches online for protocol files: everything is local.
# Usage: bash tools/fetch-bundles.sh
set -uo pipefail   # no -e: every failure is handled explicitly below with clear messages
cd "$(dirname "$0")/.."
mkdir -p module/bin

# Pinned known-good versions (used if "latest" resolution or download fails)
XRAY_FALLBACK="v26.12.22"
SINGBOX_FALLBACK="v1.14.11"

latest_tag() { # latest_tag <owner/repo> <fallback>
  # Resolve via the redirect on /releases/latest — no GitHub API call, so the
  # anonymous rate limit (60 req/h per IP) can never break this step and
  # produce a malformed download URL.
  local t
  t=$(curl -fsSI --connect-timeout 15 -o /dev/null -w '%{redirect_url}' "https://github.com/$1/releases/latest" | sed 's#.*/tag/##')
  if [ -n "$t" ] && [ "$t" != "latest" ] && [ "$t" != "https://github.com/$1/releases/latest" ]; then
    echo "$t"
  else
    echo "$2"
  fi
}

fetch() { # fetch <url> <dest>
  echo "→ $2"
  if curl -fsSL --retry 3 --connect-timeout 15 -o "$2" "$1"; then
    echo "  OK $(stat -c%s "$2") bytes"
  else
    rm -f "$2"
    echo "  FAILED: $1"
    return 1
  fi
}

echo "== Xray-core =="
XV=$(latest_tag "XTLS/Xray-core" "$XRAY_FALLBACK")
echo "  version: $XV (pinned fallback: $XRAY_FALLBACK)"
if ! fetch "https://github.com/XTLS/Xray-core/releases/download/${XV}/Xray-linux-64.zip" module/bin/Xray-linux-64.zip; then
  ok=0
  if [ "$XV" != "$XRAY_FALLBACK" ]; then
    echo "  retrying with pinned $XRAY_FALLBACK ..."
    fetch "https://github.com/XTLS/Xray-core/releases/download/${XRAY_FALLBACK}/Xray-linux-64.zip" module/bin/Xray-linux-64.zip && ok=1
  fi
  if [ "$ok" != "1" ]; then
    echo "ERROR: Xray download failed even with pinned $XRAY_FALLBACK."
    echo "Manual fallback: open this URL in your browser and save the file as module/bin/Xray-linux-64.zip :"
    echo "  https://github.com/XTLS/Xray-core/releases/download/${XRAY_FALLBACK}/Xray-linux-64.zip"
    exit 1
  fi
  XV="$XRAY_FALLBACK"
fi
echo "$XV" > module/bin/xray.version

echo "== sing-box =="
SV=$(latest_tag "SagerNet/sing-box" "$SINGBOX_FALLBACK")
echo "  version: $SV (pinned fallback: $SINGBOX_FALLBACK)"
if ! fetch "https://github.com/SagerNet/sing-box/releases/download/${SV}/sing-box-${SV#v}-linux-amd64.tar.gz" module/bin/sing-box.tar.gz; then
  ok=0
  if [ "$SV" != "$SINGBOX_FALLBACK" ]; then
    echo "  retrying with pinned $SINGBOX_FALLBACK ..."
    fetch "https://github.com/SagerNet/sing-box/releases/download/${SINGBOX_FALLBACK}/sing-box-${SINGBOX_FALLBACK#v}-linux-amd64.tar.gz" module/bin/sing-box.tar.gz && ok=1
  fi
  if [ "$ok" != "1" ]; then
    echo "ERROR: sing-box download failed even with pinned $SINGBOX_FALLBACK."
    echo "Manual fallback: open this URL in your browser and save the file as module/bin/sing-box.tar.gz :"
    echo "  https://github.com/SagerNet/sing-box/releases/download/${SINGBOX_FALLBACK}/sing-box-${SINGBOX_FALLBACK#v}-linux-amd64.tar.gz"
    exit 1
  fi
  SV="$SINGBOX_FALLBACK"
fi
echo "$SV" > module/bin/sing-box.version

echo "== SHA256 =="
( cd module/bin && sha256sum Xray-linux-64.zip sing-box.tar.gz > SHA256SUMS && cat SHA256SUMS )

echo
echo "Done. Commit these files:"
echo "  git add module/bin && git commit -m 'bundles' && git push origin main"
echo "The VPS installer will now work fully offline for protocol files."
