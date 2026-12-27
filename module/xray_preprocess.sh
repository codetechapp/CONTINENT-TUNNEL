#!/bin/sh
# CONTINENT TUNNEL - prepare le fichier Xray lisible par Xray-core.
# /etc/xray/config.json contient des lignes de marqueurs (#vless, #vmess, ...)
# utilisees par les scripts de gestion des comptes. Ce script retire ces
# lignes de commentaire et produit un JSON valide dans /run/xray/config.json.
set -eu

SRC="${1:-/etc/xray/config.json}"
DST="${2:-/run/xray/config.json}"

[ -r "$SRC" ] || { echo "xray-preprocess: fichier introuvable: $SRC" >&2; exit 1; }

mkdir -p /run/xray
TMP="$DST.tmp"
grep -v '^[[:space:]]*#' "$SRC" > "$TMP" || true
chmod 644 "$TMP"

if [ -x /usr/local/bin/xray ]; then
    if ! /usr/local/bin/xray run -test -config "$TMP" >/dev/null 2>&1; then
        echo "xray-preprocess: configuration Xray invalide: $SRC" >&2
        rm -f "$TMP"
        exit 1
    fi
fi

mv -f "$TMP" "$DST"
chown www-data:www-data /run/xray "$DST" 2>/dev/null || true
exit 0
