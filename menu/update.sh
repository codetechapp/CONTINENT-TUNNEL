#!/bin/bash
# CONTINENT TUNNEL - Mise a jour sure et automatique.
# Sauvegarde, verification SHA-256, installation, migrations, redemarrage cible,
# controle sante, rollback automatique. Non interactif avec --auto ou --yes.
set -u

AUTO=0
ASSUME_YES=0
FORCE=0
for arg in "$@"; do
    case "$arg" in
        --auto) AUTO=1; ASSUME_YES=1 ;;
        --yes|-y) ASSUME_YES=1 ;;
        --force) FORCE=1 ;;
    esac
done
[ "$AUTO" = "1" ] && ASSUME_YES=1

[ -f /etc/continent/repo.conf ] && . /etc/continent/repo.conf
SERVER_HOST="${SERVER_HOST:-https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main}"
MODULES="__init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core cert_core license_core update_core"
MENU_SCRIPTS="menu ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard continent_bot_panel rollback update uninstall"
BACKUP_DIR=/var/backups/continent
LIB=/opt/continent/lib
CLI=/opt/continent/continent_cli.py
STAMP=$(date +%Y%m%d-%H%M%S)
TMP=$(mktemp -d /tmp/continent-update.XXXXXX)
CODE_BK="$BACKUP_DIR/update-code-$STAMP.tar.gz"
PRE_BACKUP=""
FAILED=0
LOCK_FILE=/run/continent-update.lock
[ -d /run ] || LOCK_FILE=/tmp/continent-update.lock

say()  { echo "[*] $*"; }
ok()   { echo "    OK: $*"; }
warn() { echo "    ATTENTION: $*"; }
err()  { echo "    ECHEC: $*" >&2; FAILED=1; }
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT

# Verrou : jamais deux mises a jour en parallele.
exec 9>"$LOCK_FILE" 2>/dev/null || true
if command -v flock >/dev/null 2>&1; then
    if ! flock -n 9; then
        echo "Mise a jour deja en cours (verrou occupe) : operation ignoree."
        exit 0
    fi
fi

fetch_file() {
    wget -q --timeout=20 --tries=3 -O "$2" "${SERVER_HOST}/$1" && [ -s "$2" ]
}

sha_of() { sha256sum "$1" | awk '{print $1}'; }

cmp_ver() {
    python3 - "$1" "$2" <<'PY'
import re
import sys


def v(s):
    n = [int(x) for x in re.findall(r"\d+", s or "")[:4]]
    while len(n) < 3:
        n.append(0)
    return tuple(n)


a, b = v(sys.argv[1]), v(sys.argv[2])
print(0 if a == b else (1 if a > b else -1))
PY
}

rollback_update() {
    echo ""
    echo "[!] Echec de la mise a jour : retour a la version precedente."
    if [ -f "$CODE_BK" ]; then
        if ! tar tzf "$CODE_BK" 2>/dev/null | grep -qx 'opt/continent/VERSION'; then
            rm -f /opt/continent/VERSION
        fi
        tar xzf "$CODE_BK" -C / 2>/dev/null && echo "[*] Code precedent restaure."
    fi
    if [ -n "$PRE_BACKUP" ] && [ -f "$PRE_BACKUP" ] && [ -f "$CLI" ]; then
        python3 "$CLI" backup restore "$PRE_BACKUP" >/dev/null 2>&1 && echo "[*] Base precedente restauree."
    fi
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl try-restart continentpanel >/dev/null 2>&1 || true
    systemctl is-enabled continentbot >/dev/null 2>&1 && systemctl try-restart continentbot >/dev/null 2>&1 || true
    systemctl try-restart xray >/dev/null 2>&1 || true
    nginx -t >/dev/null 2>&1 && (systemctl reload nginx >/dev/null 2>&1 || systemctl restart nginx >/dev/null 2>&1) || true
    exit 1
}

clear
echo "┏━━━━━━━━━━━━━━━━━━ CONTINENT TUNNEL - MISE A JOUR ━━━━━━━━━━━━━━━━━━┓"
echo "┃  Sauvegarde, verification SHA-256, installation, sante, rollback.  ┃"
echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"

# 1. Metadonnees de version et politique de mise a jour.
mkdir -p "$TMP/control"
fetch_file update.json "$TMP/control/update.json" || { echo "ECHEC: update.json introuvable sur la source."; exit 1; }
fetch_file version "$TMP/control/version" || { echo "ECHEC: fichier version introuvable."; exit 1; }
fetch_file SHA256SUMS "$TMP/control/SHA256SUMS" || { echo "ECHEC: SHA256SUMS introuvable."; exit 1; }

check_control_sum() {
    local name="$1" file="$2" exp
    exp=$(awk -v n="$name" '{p=$2; sub(/^\*/,"",p); if (p==n) {print $1; exit}}' "$TMP/control/SHA256SUMS")
    [ -n "$exp" ] || { echo "ECHEC: $name absent de SHA256SUMS."; exit 1; }
    [ "$(sha_of "$file")" = "$exp" ] || { echo "ECHEC: integrite de $name invalide."; exit 1; }
}
check_control_sum update.json "$TMP/control/update.json"
check_control_sum version "$TMP/control/version"

META_LINES=$(python3 - "$TMP/control/update.json" <<'PY'
import json
import re
import shlex
import sys

d = json.load(open(sys.argv[1], encoding="utf-8"))
ver = str(d.get("version", ""))
ch = str(d.get("channel", "stable")).lower()
if ch != "stable" or not re.match(r"^\d+(\.\d+){1,3}$", ver):
    print("META_VALID=0")
    raise SystemExit(0)
print("META_VALID=1")
print("REMOTE_VER=%s" % shlex.quote(ver))
print("MIN_VER=%s" % shlex.quote(str(d.get("minimum_version") or "0.0.0")))
print("MANDATORY=%s" % ("1" if d.get("mandatory") else "0"))
print("RELEASED=%s" % shlex.quote(str(d.get("released") or "")))
print("NOTES=%s" % shlex.quote(str(d.get("notes") or "")))
PY
)
META_VALID=0
REMOTE_VER=""; MIN_VER="0.0.0"; MANDATORY=0; RELEASED=""; NOTES=""
eval "$META_LINES"
if [ "$META_VALID" != "1" ]; then
    echo "ECHEC: metadonnees de version invalides ou canal non stable refuse."
    exit 1
fi
if [ "$(tr -d '\r\n' < "$TMP/control/version")" != "$REMOTE_VER" ]; then
    echo "ECHEC: version publiee ($REMOTE_VER) differente du fichier version."
    exit 1
fi

INST_VER=""
[ -f /opt/continent/VERSION ] && INST_VER=$(tr -d '\r\n' < /opt/continent/VERSION)
[ -z "$INST_VER" ] && [ -f /etc/version ] && INST_VER=$(tr -d '\r\n' < /etc/version)
[ -n "$INST_VER" ] || INST_VER="0.0.0"
REL=$(cmp_ver "$REMOTE_VER" "$INST_VER")
if [ "$REL" -le 0 ] && [ "$FORCE" != "1" ]; then
    echo "    Version installee : $INST_VER"
    echo "    Version disponible : $REMOTE_VER"
    echo "    Aucune mise a jour a appliquer (version stable identique ou plus ancienne)."
    exit 0
fi
REQUIRED=$(python3 - "$INST_VER" "$MIN_VER" "$MANDATORY" <<'PY'
import sys


def v(s):
    n = [int(x) for x in __import__("re").findall(r"\d+", s or "")[:4]]
    while len(n) < 3:
        n.append(0)
    return tuple(n)


inst, mini, mand = v(sys.argv[1]), v(sys.argv[2]), sys.argv[3] == "1"
print("1" if (mand or inst < mini) else "0")
PY
)

echo ""
echo "    Version installee          : $INST_VER"
echo "    Version disponible         : $REMOTE_VER"
echo "    Version minimale autorisee : $MIN_VER"
echo "    Mise a jour obligatoire    : $([ "$MANDATORY" = "1" ] && echo oui || echo non)"
echo "    Mise a jour requise        : $([ "$REQUIRED" = "1" ] && echo oui || echo non)"
[ -n "$RELEASED" ] && echo "    Publiee le                 : $RELEASED"
[ -n "$NOTES" ] && echo "    Notes                      : $NOTES"
echo ""

# 2. Licence : les mises a jour protegees sont refusees si la licence est invalide.
if [ -f "$LIB/license_core.py" ]; then
    if [ ! -f /etc/continent/license.key ]; then
        echo "ECHEC: mise a jour refusee (licence absente)."
        exit 1
    fi
    if ! python3 - <<'PY'
import sys

sys.path.insert(0, "/opt/continent/lib")
import license_core

ok, res = license_core.guard()
if not ok:
    sys.stderr.write((res.get("message") or "Licence invalide.") + "\n")
raise SystemExit(0 if ok else 1)
PY
    then
        echo "ECHEC: mise a jour refusee (licence invalide ou expiree)."
        exit 1
    fi
fi

if [ "$ASSUME_YES" != "1" ]; then
    read -r -p "  Appliquer la mise a jour $INST_VER -> $REMOTE_VER ? (oui/non) : " confirm || confirm="non"
    confirm=$(printf '%s' "$confirm" | tr '[:upper:]' '[:lower:]')
    case "$confirm" in
        oui|o|y|yes) ;;
        *) echo "  Mise a jour annulee."; exit 0 ;;
    esac
fi

# 3. Sauvegarde du code et de la base avant toute modification.
mkdir -p "$BACKUP_DIR"
FILES_ARR=()
for p in opt/continent opt/continent_panel etc/continent_bot etc/continent etc/version etc/nginx/nginx.conf \
         etc/profile.d/continent-menu.sh usr/local/bin/ssl_renew.sh usr/local/bin/xray-preprocess.sh \
         etc/systemd/system/continent-auto-update.service etc/systemd/system/continent-auto-update.timer \
         etc/systemd/system/continent-license.service etc/systemd/system/continent-license.timer; do
    [ -e "/$p" ] && FILES_ARR+=("$p")
done
for s in $MENU_SCRIPTS continent; do
    [ -e "/usr/local/sbin/$s" ] && FILES_ARR+=("usr/local/sbin/$s")
done
if [ ${#FILES_ARR[@]} -gt 0 ]; then
    tar czf "$CODE_BK" -C / \
        --exclude='etc/continent_bot/config.json' \
        --exclude='etc/continent/license.key' \
        --exclude='etc/continent/license.json' \
        --exclude='etc/continent/public_ip' \
        --exclude='etc/continent/continent.db' \
        --exclude='etc/continent/continent.db-wal' \
        --exclude='etc/continent/continent.db-shm' \
        --exclude='opt/continent_panel/credentials.txt' \
        --exclude='__pycache__' --exclude='*.pyc' \
        "${FILES_ARR[@]}" 2>/dev/null || true
    chmod 600 "$CODE_BK" 2>/dev/null || true
fi
if [ -f "$CLI" ] && [ -f /etc/continent/continent.db ]; then
    PRE_BACKUP=$(python3 "$CLI" backup create --note "avant mise a jour" 2>/dev/null | \
        python3 -c 'import sys,json; print(json.load(sys.stdin).get("file",""))' 2>/dev/null || true)
fi
say "Sauvegarde code : $CODE_BK"
[ -n "$PRE_BACKUP" ] && say "Sauvegarde base : $PRE_BACKUP"

# 4. Telechargement de tous les fichiers PUBLIES et verification SHA-256.
mkdir -p "$TMP/files"
say "Telechargement verifie depuis la source publiee..."
while read -r sum path; do
    [ -n "${sum:-}" ] || continue
    case "$sum" in \#*) continue ;; esac
    path="${path#\*}"
    path="${path#./}"
    case "$path" in
        /*|*..*) echo "ECHEC: chemin refuse dans SHA256SUMS: $path"; exit 1 ;;
    esac
    mkdir -p "$(dirname "$TMP/files/$path")"
    if ! fetch_file "$path" "$TMP/files/$path"; then
        echo "ECHEC: telechargement impossible: $path"
        exit 1
    fi
    got=$(sha_of "$TMP/files/$path")
    if [ "$got" != "$sum" ]; then
        echo "ECHEC: SHA-256 incorrect pour $path"
        exit 1
    fi
done < "$TMP/control/SHA256SUMS"

for m in $MODULES; do
    [ -f "$TMP/files/module/$m.py" ] || { echo "ECHEC: module/$m.py absent du manifeste."; exit 1; }
done
[ -f "$TMP/files/module/continent_cli.py" ] || { echo "ECHEC: continent_cli.py absent."; exit 1; }
for s in $MENU_SCRIPTS; do
    [ -f "$TMP/files/menu/$s.sh" ] || { echo "ECHEC: menu/$s.sh absent du manifeste."; exit 1; }
done
[ "$(tr -d '\r\n' < "$TMP/files/version")" = "$REMOTE_VER" ] || { echo "ECHEC: fichier version telecharge incoherent."; exit 1; }
ok "Tous les fichiers sont verifies par SHA-256."

# 5. Verification syntaxique avant toute installation.
python3 -m py_compile "$TMP"/files/module/*.py "$TMP/files/menu/console.py" \
    "$TMP/files/menu/continentpanel.py" "$TMP/files/menu/continentbot.py" || {
    echo "ECHEC: syntaxe Python invalide : aucune modification appliquee."; exit 1; }
for s in $MENU_SCRIPTS; do
    bash -n "$TMP/files/menu/$s.sh" || { echo "ECHEC: syntaxe shell invalide: menu/$s.sh"; exit 1; }
done
for f in "$TMP"/files/systemd/*.sh; do
    [ -f "$f" ] && { bash -n "$f" || { echo "ECHEC: syntaxe invalide: $f"; exit 1; }; }
done
ok "Fichiers valides (Python et shell)."

# 6. Installation.
mkdir -p "$LIB" /opt/continent_panel/modules /etc/continent_bot/modules /etc/continent /etc/nginx/conf.d /etc/profile.d /etc/systemd/system
for m in $MODULES; do
    install -m 644 "$TMP/files/module/$m.py" "$LIB/$m.py" || rollback_update
    install -m 644 "$TMP/files/module/$m.py" "/opt/continent_panel/modules/$m.py" || rollback_update
    install -m 644 "$TMP/files/module/$m.py" "/etc/continent_bot/modules/$m.py" || rollback_update
done
install -m 755 "$TMP/files/menu/console.py" /opt/continent/console.py || rollback_update
install -m 755 "$TMP/files/module/continent_cli.py" "$CLI" || rollback_update
install -m 755 "$TMP/files/menu/continentpanel.py" /opt/continent_panel/continentpanel.py || rollback_update
install -m 755 "$TMP/files/menu/continentbot.py" /etc/continent_bot/continentbot.py || rollback_update
for s in $MENU_SCRIPTS; do
    if [ "$s" = "update" ]; then
        install -m 755 "$TMP/files/menu/update.sh" /usr/local/sbin/update.new && mv -f /usr/local/sbin/update.new /usr/local/sbin/update || rollback_update
    else
        install -m 755 "$TMP/files/menu/$s.sh" "/usr/local/sbin/$s" || rollback_update
    fi
done
ln -sf /usr/local/sbin/menu /usr/local/sbin/continent
[ -f "$TMP/files/systemd/continent-auto-update.service" ] && install -m 644 "$TMP/files/systemd/continent-auto-update.service" /etc/systemd/system/continent-auto-update.service
[ -f "$TMP/files/systemd/continent-auto-update.timer" ] && install -m 644 "$TMP/files/systemd/continent-auto-update.timer" /etc/systemd/system/continent-auto-update.timer
[ -f "$TMP/files/systemd/continent-license.service" ] && install -m 644 "$TMP/files/systemd/continent-license.service" /etc/systemd/system/continent-license.service
[ -f "$TMP/files/systemd/continent-license.timer" ] && install -m 644 "$TMP/files/systemd/continent-license.timer" /etc/systemd/system/continent-license.timer
if [ -f "$TMP/files/systemd/continent-menu.sh" ]; then
    install -m 644 "$TMP/files/systemd/continent-menu.sh" /etc/profile.d/continent-menu.sh || rollback_update
fi
if [ -f "$TMP/files/module/ssl_renew.sh" ]; then
    install -m 755 "$TMP/files/module/ssl_renew.sh" /usr/local/bin/ssl_renew.sh || rollback_update
fi
if [ -f "$TMP/files/module/xray_preprocess.sh" ]; then
    install -m 755 "$TMP/files/module/xray_preprocess.sh" /usr/local/bin/xray_preprocess.sh || rollback_update
fi
[ -f "$TMP/files/module/issue.net" ] && install -m 644 "$TMP/files/module/issue.net" /etc/issue.net
mkdir -p /etc/xray
[ -f "$TMP/files/port_info" ] && install -m 644 "$TMP/files/port_info" /etc/xray/port_info
install -m 644 "$TMP/files/version" /opt/continent/VERSION || rollback_update
install -m 644 "$TMP/files/version" /etc/version || rollback_update

# Migration nginx : ne remplace que notre configuration (jamais une config personnalisee).
if [ -f "$TMP/files/module/nginx.conf" ]; then
    if [ ! -f /etc/nginx/nginx.conf ] || grep -q "continent_routes.conf" /etc/nginx/nginx.conf; then
        [ -f /etc/nginx/nginx.conf ] && cp -f /etc/nginx/nginx.conf "$BACKUP_DIR/nginx.conf.before-$STAMP" 2>/dev/null || true
        DOMAIN=""
        [ -f /etc/xray/domain ] && DOMAIN=$(tr -d '\r\n' < /etc/xray/domain)
        [ -z "$DOMAIN" ] && [ -f /root/domain ] && DOMAIN=$(tr -d '\r\n' < /root/domain)
        install -m 644 "$TMP/files/module/nginx.conf" /etc/nginx/nginx.conf
        [ -n "$DOMAIN" ] && sed -i "s/server_name \*\\.xxxxxx;/server_name *.${DOMAIN};/" /etc/nginx/nginx.conf
        ok "Configuration nginx CONTINENT TUNNEL mise a jour (domaine ${DOMAIN:-inconnu})."
    else
        warn "nginx.conf personnalise conserve (pas de remplacement automatique)."
    fi
fi
ok "Code installe (version $REMOTE_VER)."

# 7. Migrations et configuration (idempotent, sans ecraser les donnees ni le domaine).
python3 /opt/continent_panel/continentpanel.py --init >/dev/null 2>&1 || true
python3 /opt/continent_panel/continentpanel.py --migrate >/dev/null 2>&1 || true
python3 "$CLI" init >/dev/null 2>&1 || warn "Initialisation partielle (base existante conservee)."
if ! python3 "$CLI" apply; then
    warn "Application Xray/npm initiale en echec : tentative d'emission du certificat..."
    python3 "$CLI" cert ensure >/dev/null 2>&1 || true
    if ! python3 "$CLI" apply; then
        err "Application Xray/nginx refusee."
        rollback_update
    fi
fi
ok "Configuration Xray et routes nginx appliquees."

# 8. Verification nginx + sante, redemarrage cible uniquement.
if [ -f /etc/nginx/nginx.conf ]; then
    if ! nginx -t >/dev/null 2>&1; then
        err "nginx -t refuse la configuration."
        rollback_update
    fi
fi
systemctl daemon-reload >/dev/null 2>&1 || true
systemctl try-restart continentpanel >/dev/null 2>&1 || true
if systemctl is-enabled continentbot >/dev/null 2>&1; then
    systemctl try-restart continentbot >/dev/null 2>&1 || true
fi
systemctl try-restart xray >/dev/null 2>&1 || true
systemctl reload nginx >/dev/null 2>&1 || systemctl restart nginx >/dev/null 2>&1 || true
systemctl enable --now continent-auto-update.timer >/dev/null 2>&1 || true
systemctl enable --now continent-license.timer >/dev/null 2>&1 || true
systemctl reload cron >/dev/null 2>&1 || true

HEALTH=1
for i in 1 2 3 4 5 6 7 8 9 10; do
    if python3 - <<'PY' >/dev/null 2>&1
import json
import urllib.request

with urllib.request.urlopen("http://127.0.0.1:8787/api/health", timeout=2) as r:
    d = json.loads(r.read().decode())
raise SystemExit(0 if d.get("ok") else 1)
PY
    then HEALTH=0; break; fi
    sleep 1
done
if [ "$HEALTH" -ne 0 ]; then
    err "Le panel ne repond pas au controle sante."
    rollback_update
fi
if [ -f /etc/xray/config.json ]; then
    python3 -c 'import json,sys; json.load(open(sys.argv[1], encoding="utf-8"))' /etc/xray/config.json \
        || { err "Config Xray invalide."; rollback_update; }
fi
if [ -x /usr/local/bin/xray ]; then
    /usr/local/bin/xray run -test -config /etc/xray/config.json >/dev/null 2>&1 \
        || { err "Xray refuse la configuration."; rollback_update; }
    if systemctl list-unit-files 2>/dev/null | grep -q '^xray.service'; then
        if ! systemctl is-active --quiet xray; then
            systemctl reset-failed xray >/dev/null 2>&1 || true
            systemctl start xray >/dev/null 2>&1 || true
            sleep 2
        fi
        if ! systemctl is-active --quiet xray; then
            err "Le service Xray n'est pas actif apres mise a jour."
            rollback_update
        fi
    fi
fi
DOMAIN=""
[ -f /etc/xray/domain ] && DOMAIN=$(tr -d '\r\n' < /etc/xray/domain)
if [ -n "$DOMAIN" ]; then
    CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 6 --resolve "${DOMAIN}:443:127.0.0.1" "https://${DOMAIN}/panel/api/health" 2>/dev/null || true)
    if [ "$CODE" != "200" ]; then
        err "Panel HTTPS local non accessible apres mise a jour (code ${CODE:-aucun})."
        rollback_update
    fi
fi
if [ -f "$LIB/license_core.py" ]; then
    python3 - <<'PY' >/dev/null 2>&1         || { err "Licence absente ou invalide apres mise a jour (activer la licence avant la mise a jour)."; rollback_update; }
import sys

sys.path.insert(0, "/opt/continent/lib")
import license_core

ok, _res = license_core.guard()
raise SystemExit(0 if ok else 1)
PY
fi
ok "Controle sante OK (panel, HTTPS, nginx, Xray, licence)."

# 9. Menage des anciennes archives de code (10 max).
ls -1t "$BACKUP_DIR"/update-code-*.tar.gz 2>/dev/null | tail -n +11 | xargs -r rm -f

echo "┗━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┛"
echo "[*] Mise a jour terminee : $INST_VER -> $REMOTE_VER. Commandes : menu / continent"
