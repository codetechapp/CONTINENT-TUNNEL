#!/bin/sh
# CONTINENT TUNNEL - prepare le fichier Xray lisible par Xray-core.
# Le backend genere /etc/xray/config.json en JSON valide. Ce script reste
# compatible avec un ancien fichier contenant des lignes de marqueurs (#...)
# et valide le resultat avant de le publier dans /run/xray/config.json.
set -eu

SRC="${1:-/etc/xray/config.json}"
DST="${2:-/run/xray/config.json}"

[ -r "$SRC" ] || { echo "xray-preprocess: fichier introuvable: $SRC" >&2; exit 1; }

mkdir -p "$(dirname "$DST")"
# Xray 26+ detecte le format par l'extension : le fichier de test doit finir par .json.
TMP="${DST}.new.json"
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
chown www-data:www-data "$(dirname "$DST")" "$DST" 2>/dev/null || true
exit 0
