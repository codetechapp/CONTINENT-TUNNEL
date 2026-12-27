#!/bin/bash
# CONTINENT TUNNEL - Installation (VPS Debian/Ubuntu, root).
# Ordre : licence (avant domaine), domaine/DNS, reseau, dependances, moteurs,
# code, base, SSL, protocoles, ports, pare-feu, panel, bot, services, controles.
# Ne modifie pas PATH/HOME/SHELL/LANG/TERM/USER, ne lance pas apt upgrade.
set -u

readonly REPO_HOST="github.com"
readonly REPO_USER="codetechapp"
readonly REPO_NAME="CONTINENT-TUNNEL"
readonly REPO_BRANCH="main"
readonly SERVER_HOST="https://raw.githubusercontent.com/${REPO_USER}/${REPO_NAME}/${REPO_BRANCH}"
readonly TIMEZONE="Asia/Kuala_Lumpur"
readonly MODULES="__init__ store ports_core xray_conf xray_core configs_core continent_core ssh_core zivpn_core backup_core telegram_api system_core admin_core cert_core license_core update_core"
readonly MENU_SCRIPTS="menu ssh vless vmess trojan socks zivpn port domain expiry status log dns iptools netguard continent_bot_panel rollback update uninstall"
readonly LIB=/opt/continent/lib
readonly CLI=/opt/continent/continent_cli.py
readonly TOTAL_STEPS=21

TMP=$(mktemp -d /tmp/continent-install.XXXXXX)
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3 || true)
MYIP=""
DOMAIN=""
LICENSE_KEY=""
LICENSE_EXPIRES=""
LICENSE_DAYS=""

step() { printf '\n\033[1;36m[%s/%s] %s\033[0m\n' "$1" "$TOTAL_STEPS" "$2"; }
info() { printf '    %s\n' "$*"; }
ok()   { printf '    \033[32mOK\033[0m : %s\n' "$*"; }
warn() { printf '    \033[33mATTENTION\033[0m : %s\n' "$*"; }
die()  { printf '\n\033[31mECHEC : %s\033[0m\n' "$*" >&2; exit 1; }

fetch() {
    # fetch <chemin relatif depot> <destination>
    wget -q --timeout=20 --tries=3 -O "$2" "${SERVER_HOST}/$1" && [ -s "$2" ]
}

box_top()    { printf '╔%s╗\n' "$(printf '═%.0s' $(seq 1 68))"; }
box_bottom() { printf '╚%s╝\n' "$(printf '═%.0s' $(seq 1 68))"; }
box_center() {
    local t="$1" len pad right
    t="${t:0:66}"
    len=${#t}
    pad=$(( (66 - len) / 2 ))
    right=$(( 66 - len - pad ))
    [ "$right" -lt 0 ] && right=0
    printf '║ %*s%s%*s ║\n' "$pad" "" "$t" "$right" ""
}
box_line() {
    local t="$1"
    t="${t:0:66}"
    printf '║ %-66s ║\n' "$t"
}

check_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        if [[ "${ID:-}" == "ubuntu" || "${ID:-}" == "debian" ]]; then
            return 0
        fi
        die "OS non supporte : ${ID:-inconnu} (Debian/Ubuntu requis)."
    fi
    die "OS impossible a detecter."
}

check_virt() {
    if command -v systemd-detect-virt >/dev/null 2>&1; then
        [ "$(systemd-detect-virt)" = "openvz" ] && die "OpenVZ non supporte."
    fi
    return 0
}

show_terms() {
    clear
    box_top
    box_center "CONTINENT TUNNEL - CONDITIONS"
    box_line ""
    box_line "  Service fourni tel quel (sans garantie)."
    box_line "  Utilisation legale uniquement. Pas de torrent, pas de piratage."
    box_line "  L'equipe n'est pas responsable des pertes de donnees ou fuites."
    box_line "  Les conditions peuvent changer sans preavis."
    box_line ""
    box_line "  [1] Accepter les conditions"
    box_line "  [2] Refuser et quitter"
    box_line "  Auto Script By Continent Team - PPS TECH"
    box_bottom
    local opt=""
    while true; do
        read -r -p "  Choix : " opt || opt=2
        case "$opt" in
            1|01) return 0 ;;
            2|02) echo "  Conditions refusees. Aucune modification effectuee."; exit 0 ;;
            *) echo "  Choix invalide (1 ou 2)." ;;
        esac
    done
}

preflight() {
    local missing="" c
    for c in wget curl python3 systemctl apt-get; do
        command -v "$c" >/dev/null 2>&1 || missing="$missing $c"
    done
    [ -z "$missing" ] || die "Outils manquants :$missing"
    "$PY" -c 'import sqlite3' || die "Module Python sqlite3 manquant."
    wget -q --timeout=10 --tries=2 -O /dev/null "${SERVER_HOST}/version" || die "Depot GitHub inaccessible : $SERVER_HOST"
    fetch module/license_core.py "$TMP/license_core.py" || die "Module de licence introuvable dans le depot."
    MYIP=$(curl -s --max-time 10 ifconfig.me 2>/dev/null || wget -qO- --timeout=10 ipv4.icanhazip.com 2>/dev/null || true)
    MYIP=$(printf '%s' "$MYIP" | tr -d '[:space:]')
    [ -n "$MYIP" ] || die "Impossible de detecter l'IP publique du VPS."
    ok "OS, outils, depot GitHub et IP publique ($MYIP) verifies."
}

# ---------------------------------------------------------------------------
# Licence (interface en anglais, avant toute demande de domaine)
# ---------------------------------------------------------------------------
license_lines_from_json() {
    "$PY" - "$1" > "$TMP/lic_display.txt" <<'PYEOF'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as f:
        d = json.load(f)
except Exception:
    print("Status      : UNVERIFIED")
    print("Message     : Cannot read the license validation result.")
    raise SystemExit(0)
st = d.get("status") or "unknown"
eng = {"valid": "VALID", "expired": "EXPIRED", "ip_denied": "IP NOT AUTHORIZED",
       "unknown_key": "UNKNOWN KEY", "suspended": "SUSPENDED",
       "unverified": "UNVERIFIED", "invalid_format": "INVALID FORMAT", "missing": "MISSING"}
print("Status      : %s" % eng.get(st, st.upper()))
print("Key         : %s" % (d.get("key") or "-"))
if d.get("customer"):
    print("Customer    : %s" % d["customer"])
exp = d.get("expires") or "-"
if d.get("days_left") is not None:
    exp += " (%+d days)" % d["days_left"]
print("Expires     : %s" % exp)
print("Server IP   : %s" % (d.get("ip") or "unknown"))
print("Allowed IPs : %s" % (", ".join(d.get("ips") or []) or "-"))
srcmap = {"remote": "central source (signed)", "cache": "local signed cache", "none": "none"}
print("Source      : %s" % srcmap.get(d.get("source"), d.get("source") or "-"))
msgs = {
    "valid": "License is valid.",
    "expired": "License expired on %s." % (d.get("expires") or "?"),
    "ip_denied": "This server IP (%s) is not authorized for this license." % (d.get("ip") or "unknown"),
    "unknown_key": "This license key is unknown.",
    "suspended": "This license is suspended or revoked.",
    "unverified": "License cannot be verified (central source unreachable or no signed cache).",
    "invalid_format": "Invalid key format (expected XXXXX-XXXXX-XXXXX-XXXXX-XXXXX).",
    "missing": "No license key provided.",
}
print("Message     : %s" % msgs.get(st, d.get("message") or "License validation failed."))
if not d.get("remote_ok"):
    print("Network     : central source unreachable; local signed cache used.")
PYEOF
}

license_frame() {
    # $1 = mode (input|result)
    clear
    box_top
    box_center "CONTINENT TUNNEL"
    box_center "PPS TECH"
    box_line ""
    box_center "LICENSE ACTIVATION"
    box_line ""
    if [ "$1" = "input" ]; then
        box_line "  Format : XXXXX-XXXXX-XXXXX-XXXXX-XXXXX"
        box_line "  The key is verified online against the signed central source."
        box_line "  The license must be valid for this server IP and date."
        box_line ""
        box_line "  License key : ____________________________________"
        box_bottom
    else
        local line
        if [ -f "$TMP/lic_display.txt" ]; then
            while IFS= read -r line; do
                line="${line%$'\r'}"
                box_line "  $line"
            done < "$TMP/lic_display.txt"
        fi
        box_bottom
    fi
}

license_validate_key() {
    local key="$1"
    : > "$TMP/lic.json"
    CONTINENT_LICENSE_KEY="$key" "$PY" "$TMP/license_core.py" validate --key "$key" --json > "$TMP/lic.json" 2>/dev/null || true
    [ -s "$TMP/lic.json" ] || echo '{"status":"unverified","message":"validation failed"}' > "$TMP/lic.json"
    license_lines_from_json "$TMP/lic.json"
    "$PY" - "$TMP/lic.json" <<'PYEOF'
import json
import sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
raise SystemExit(0 if d.get("valid") else 1)
PYEOF
}

ask_license() {
    local key rc ans
    while true; do
        license_frame input
        echo
        read -r -p "  License key : " key || die "Aucune cle de licence fournie. Installation interrompue."
        key=$(printf '%s' "$key" | tr '[:lower:]' '[:upper:]' | tr -d '[:space:]\-_')
        if [ ${#key} -ne 25 ]; then
            license_frame input
            echo
            echo "  Invalid key format. Expected XXXXX-XXXXX-XXXXX-XXXXX-XXXXX."
            sleep 1
            continue
        fi
        key=$(printf '%s' "$key" | sed 's/.\{5\}/&-/g; s/-$//')
        LICENSE_KEY="$key"
        echo
        echo "  Checking license against the central source..."
        if license_validate_key "$key"; then
            license_frame result
            LICENSE_EXPIRES=$("$PY" -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d.get("expires") or "-")' "$TMP/lic.json")
            LICENSE_DAYS=$("$PY" -c 'import json,sys; d=json.load(open(sys.argv[1])); v=d.get("days_left"); print("" if v is None else v)' "$TMP/lic.json")
            return 0
        fi
        license_frame result
        echo
        read -r -p "  Try another license key? [Y/n] : " ans || ans="n"
        case "$ans" in
            n|N|non|no) die "Licence non valide : installation interrompue avant toute modification." ;;
        esac
    done
}

activate_license() {
    CONTINENT_LICENSE_KEY="$LICENSE_KEY" "$PY" "$TMP/license_core.py" activate --key "$LICENSE_KEY" > "$TMP/lic_activate.txt" 2>&1 || true
    if [ ! -s /etc/continent/license.key ] || ! CONTINENT_LICENSE_KEY="$LICENSE_KEY" "$PY" "$TMP/license_core.py" status --json >/dev/null 2>&1; then
        cat "$TMP/lic_activate.txt" 2>/dev/null || true
        die "Activation de la licence impossible (etat local non enregistre)."
    fi
}

# ---------------------------------------------------------------------------
# Domaine et DNS (apres validation de licence uniquement)
# ---------------------------------------------------------------------------
ask_domain() {
    clear
    box_top
    box_center "DOMAINE DU SERVEUR"
    box_line ""
    box_line "  IP publique detectee : $MYIP"
    box_line "  Le domaine doit pointer (enregistrement A) vers cette IP."
    box_bottom
    local host dip force
    while true; do
        read -r -p "  Domaine (ex: vpn.example.com) : " host || die "Domaine annule."
        host=$(printf '%s' "$host" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')
        if [ -z "$host" ]; then echo "  Domaine vide."; continue; fi
        if ! [[ "$host" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?(\.[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?)+$ ]] || ! [[ "$host" =~ \.[a-z]{2,}$ ]]; then
            echo "  Format de domaine invalide."; continue
        fi
        dip=$(getent ahosts "$host" 2>/dev/null | awk '{print $1; exit}')
        if [ "$dip" = "$MYIP" ]; then
            DOMAIN="$host"; break
        fi
        echo "  Le domaine $host pointe vers ${dip:-aucune IP}, pas vers $MYIP."
        read -r -p "  Forcer quand meme ce domaine ? (oui/non) : " force
        case "$force" in oui|o|O|y|yes) DOMAIN="$host"; break ;; *) continue ;; esac
    done
    mkdir -p /etc/xray /etc/slowdns
    printf '%s\n' "$DOMAIN" > /etc/xray/domain
    printf '%s\n' "$DOMAIN" > /root/domain
    [ -f /root/nsdomain ] && { cp -f /root/nsdomain /etc/slowdns/nsdomain 2>/dev/null || true; }
    ok "Domaine enregistre : $DOMAIN"
}

# ---------------------------------------------------------------------------
# Reseau, dependances, moteurs
# ---------------------------------------------------------------------------
install_repo_config() {
    mkdir -p /etc/continent
    cat > /etc/continent/repo.conf <<EOF
REPO_HOST=${REPO_HOST}
REPO_USER=${REPO_USER}
REPO_NAME=${REPO_NAME}
REPO_BRANCH=${REPO_BRANCH}
SERVER_HOST="${SERVER_HOST}"
EOF
    chmod 644 /etc/continent/repo.conf
    chmod 700 /etc/continent
}

setup_host_time() {
    local hst
    hst=$(hostname)
    if ! awk '{print $2}' /etc/hosts | grep -qw "$hst"; then
        echo "$MYIP $hst" >> /etc/hosts
    fi
    if [ -f "/usr/share/zoneinfo/$TIMEZONE" ]; then
        ln -fs "/usr/share/zoneinfo/$TIMEZONE" /etc/localtime
        echo "$TIMEZONE" > /etc/timezone 2>/dev/null || true
    fi
    sysctl -w net.ipv6.conf.all.disable_ipv6=1 >/dev/null 2>&1 || true
    sysctl -w net.ipv6.conf.default.disable_ipv6=1 >/dev/null 2>&1 || true
    if grep -q "net.core.default_qdisc" /etc/sysctl.conf 2>/dev/null; then
        sed -i 's/^net.core.default_qdisc.*/net.core.default_qdisc = fq/' /etc/sysctl.conf
    else
        echo "net.core.default_qdisc = fq" >> /etc/sysctl.conf
    fi
    if grep -q "net.ipv4.tcp_congestion_control" /etc/sysctl.conf 2>/dev/null; then
        sed -i 's/^net.ipv4.tcp_congestion_control.*/net.ipv4.tcp_congestion_control = bbr/' /etc/sysctl.conf
    else
        echo "net.ipv4.tcp_congestion_control = bbr" >> /etc/sysctl.conf
    fi
    sysctl -w net.core.default_qdisc=fq >/dev/null 2>&1 || true
    sysctl -w net.ipv4.tcp_congestion_control=bbr >/dev/null 2>&1 || true
    ok "Configuration reseau : repo.conf, /etc/hosts, fuseau $TIMEZONE, BBR."
}

install_dependencies() {
    info "Installation des paquets requis (sans apt upgrade)..."
    export DEBIAN_FRONTEND=noninteractive
    export NEEDRESTART_MODE=a
    echo "iptables-persistent iptables-persistent/autosave_v4 boolean true" | debconf-set-selections 2>/dev/null || true
    echo "iptables-persistent iptables-persistent/autosave_v6 boolean true" | debconf-set-selections 2>/dev/null || true
    apt-get update -y -qq || die "apt-get update a echoue."
    apt-get install -y -qq -o Dpkg::Options::="--force-confdef" -o Dpkg::Options::="--force-confold" \
        screen curl wget jq bzip2 gzip tar unzip zip git ca-certificates openssl \
        python3 python3-pip sqlite3 cron iproute2 iputils-ping dnsutils net-tools lsof \
        socat make gcc g++ build-essential libssl-dev zlib1g-dev libreadline-dev \
        libsqlite3-dev libwrap0-dev dropbear fail2ban nginx iptables iptables-persistent \
        vnstat rsyslog || die "Installation des paquets a echoue."
    dpkg -s nginx >/dev/null 2>&1 || die "nginx absent."
    command -v dropbear >/dev/null 2>&1 || die "dropbear absent."
    command -v openssl >/dev/null 2>&1 || die "openssl absent."
    "$PY" -c 'import sqlite3' || die "sqlite3 Python absent."
    ok "Dependances installees."
}

run_engines() {
    local scripts=("sshws.sh" "xray.sh" "vpn.sh" "websocket.sh" "setup_zivpn.sh" "setup_dns.sh" "setup_udp.sh") s
    mkdir -p "$TMP/core"
    for s in "${scripts[@]}"; do
        fetch "core/$s" "$TMP/core/$s" || warn "core/$s introuvable dans le depot."
        chmod +x "$TMP/core/$s" 2>/dev/null || true
    done
    for s in "${scripts[@]}"; do
        [ -f "$TMP/core/$s" ] || continue
        info "Moteur : $s"
        ( cd "$TMP/core" && bash "./$s" ) || warn "$s a signale une erreur."
    done
    [ -x /usr/local/bin/xray ] || die "Xray n'a pas ete installe."
    command -v nginx >/dev/null 2>&1 || die "nginx n'a pas ete installe."
    command -v dropbear >/dev/null 2>&1 || die "Dropbear n'a pas ete installe."
    ok "Moteurs installes (Xray, nginx, Dropbear, Stunnel5, WebSocket, OpenVPN/Squid/OHP, ZIVPN, SlowDNS, UDP Custom)."
}

# ---------------------------------------------------------------------------
# Code backend, base, SSL, protocoles, ports, pare-feu
# ---------------------------------------------------------------------------
install_code() {
    info "Installation du backend, du terminal, du panel et du bot..."
    mkdir -p "$LIB" /opt/continent_panel/modules /etc/continent_bot/modules /etc/continent /etc/nginx/conf.d
    local m s u
    for m in $MODULES; do
        fetch "module/$m.py" "$LIB/$m.py" || die "Echec module $m"
        cp -f "$LIB/$m.py" "/opt/continent_panel/modules/$m.py"
        cp -f "$LIB/$m.py" "/etc/continent_bot/modules/$m.py"
    done
    fetch menu/console.py /opt/continent/console.py || die "Echec console"
    fetch module/continent_cli.py "$CLI" || die "Echec CLI"
    fetch menu/continentpanel.py /opt/continent_panel/continentpanel.py || die "Echec panel"
    fetch menu/continentbot.py /etc/continent_bot/continentbot.py || die "Echec bot"
    chmod 755 /opt/continent/console.py "$CLI" /opt/continent_panel/continentpanel.py /etc/continent_bot/continentbot.py
    for s in $MENU_SCRIPTS; do
        fetch "menu/$s.sh" "/usr/local/sbin/$s" || die "Echec commande $s"
        chmod 755 "/usr/local/sbin/$s"
    done
    ln -sf /usr/local/sbin/menu /usr/local/sbin/continent
    fetch module/ssl_renew.sh /usr/local/bin/ssl_renew.sh || true
    chmod 755 /usr/local/bin/ssl_renew.sh 2>/dev/null || true
    fetch module/xray_preprocess.sh /usr/local/bin/xray-preprocess.sh || true
    chmod 755 /usr/local/bin/xray-preprocess.sh 2>/dev/null || true
    for u in continent-auto-update.service continent-auto-update.timer continent-license.service continent-license.timer; do
        fetch "systemd/$u" "/etc/systemd/system/$u" || warn "unite $u introuvable."
    done
    if fetch systemd/continent-menu.sh /etc/profile.d/continent-menu.sh; then
        chmod 644 /etc/profile.d/continent-menu.sh
    else
        warn "Script de menu automatique introuvable."
    fi
    fetch version /opt/continent/VERSION || echo "1.3.0" > /opt/continent/VERSION
    cp -f /opt/continent/VERSION /etc/version 2>/dev/null || true
    fetch module/issue.net /etc/issue.net || true
    mkdir -p /etc/xray
    fetch port_info /etc/xray/port_info || true
    chmod 755 /opt/continent /opt/continent_panel /etc/continent_bot 2>/dev/null || true

    cat > /etc/systemd/system/continentpanel.service <<'EOF'
[Unit]
Description=CONTINENT TUNNEL Web Panel
After=network.target

[Service]
User=root
WorkingDirectory=/opt/continent_panel
ExecStart=/usr/bin/python3 /opt/continent_panel/continentpanel.py
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=multi-user.target
EOF
    cat > /etc/systemd/system/continentbot.service <<'EOF'
[Unit]
Description=CONTINENT TUNNEL Telegram Bot
After=network.target

[Service]
User=root
WorkingDirectory=/etc/continent_bot
ExecStart=/usr/bin/python3 /etc/continent_bot/continentbot.py
Restart=on-failure
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

    "$PY" -m py_compile "$LIB"/*.py /opt/continent/console.py "$CLI" \
        /opt/continent_panel/continentpanel.py /etc/continent_bot/continentbot.py || die "Verification Python echouee."
    for s in $MENU_SCRIPTS; do
        bash -n "/usr/local/sbin/$s" || die "Syntaxe invalide : /usr/local/sbin/$s"
    done
    ok "Code installe (version $(cat /opt/continent/VERSION 2>/dev/null))."
}

init_database() {
    info "Initialisation de la base unifiee, des configurations par defaut et du panel..."
    "$PY" "$CLI" init > "$TMP/init.txt" 2>&1 || { cat "$TMP/init.txt"; die "Initialisation de la base echouee."; }
    "$PY" /opt/continent_panel/continentpanel.py --init > "$TMP/creds.txt" 2>/dev/null || true
    "$PY" /opt/continent_panel/continentpanel.py --migrate >/dev/null 2>&1 || true
    if [ -f /opt/continent_panel/credentials.txt ]; then
        chmod 600 /opt/continent_panel/credentials.txt
    elif [ -s "$TMP/creds.txt" ]; then
        { echo "Panel CONTINENT TUNNEL"; sed 's/^/Compte: /' "$TMP/creds.txt"; } > /opt/continent_panel/credentials.txt
        chmod 600 /opt/continent_panel/credentials.txt
    fi
    local dom_set
    dom_set=$("$PY" "$CLI" domain 2>/dev/null | tr -d '\r\n')
    [ "$dom_set" = "$DOMAIN" ] || die "Le domaine en base ($dom_set) ne correspond pas au domaine installe ($DOMAIN)."
    ok "Base initialisee (domaine $dom_set, configurations Xray par defaut)."
}

configure_ssl() {
    info "Emission du certificat TLS Let's Encrypt (acme.sh standalone)..."
    local out="" rc=0
    out=$("$PY" "$CLI" cert ensure 2>&1) || rc=$?
    [ -n "$out" ] && info "$out"
    if [ "$rc" -ne 0 ]; then
        die "Certificat TLS non obtenu. Verifiez le DNS (A vers $MYIP), le port 80 et relancez : python3 $CLI cert ensure"
    fi
    "$PY" "$CLI" cert status >/dev/null 2>&1 || die "Certificat installe mais invalide."
    ok "Certificat TLS valide pour $DOMAIN."
}

configure_protocols() {
    info "Generation de la configuration Xray et des routes nginx depuis la base..."
    local out="" rc=0
    out=$("$PY" "$CLI" apply 2>&1) || rc=$?
    [ -n "$out" ] && info "$out"
    [ "$rc" -eq 0 ] || die "Application Xray/nginx refusee. Verifiez /etc/xray/config.json et les journaux."
    "$PY" - <<'PYEOF' || die "Configuration Xray generee invalide."
import json
import subprocess
import sys

with open("/etc/xray/config.json", encoding="utf-8") as f:
    json.load(f)
r = subprocess.run(["/usr/local/bin/xray", "run", "-test", "-config", "/etc/xray/config.json"],
                   capture_output=True, text=True)
if r.returncode != 0:
    sys.stderr.write((r.stdout or "") + (r.stderr or ""))
    raise SystemExit(1)
PYEOF
    ok "Protocoles configures (Xray + routes nginx)."
}

configure_ports() {
    info "Verification des ports configures..."
    "$PY" - <<'PYEOF'
import sys

sys.path.insert(0, "/opt/continent/lib")
import store

store.init_db()
for c in store.query("SELECT name, protocol, transport, listen, port, expose, public_port, path FROM configs ORDER BY id"):
    print("    %-14s %-12s %-10s %s:%s -> %s" % (
        c["name"], c["protocol"], c["transport"], c["listen"], c["port"],
        ("nginx %s%s" % (c["public_port"], c["path"] or "")) if c["expose"] == "nginx" else "direct"))
PYEOF
    info "Ports SSH/Dropbear/Stunnel/OpenVPN/Squid/OHP/ZIVPN/UDP geres par les moteurs (voir /etc/xray/port_info)."
    ok "Ports configures verifies."
}

configure_firewall() {
    info "Application des regles de pare-feu du projet (idempotent)..."
    "$PY" - <<'PYEOF'
import sys

sys.path.insert(0, "/opt/continent/lib")
import continent_core as core

ok, msg = core.firewall_apply({"username": "installer", "role": "owner", "status": "active"})
print("    " + str(msg))
raise SystemExit(0 if ok else 1)
PYEOF
    [ $? -eq 0 ] || die "Application du pare-feu echouee."
    ok "Pare-feu applique et sauvegarde."
}

# ---------------------------------------------------------------------------
# Panel, bot, services
# ---------------------------------------------------------------------------
start_panel() {
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable continentpanel >/dev/null 2>&1 || true
    systemctl restart continentpanel || die "Demarrage du panel impossible."
    local i healthy=1
    for i in 1 2 3 4 5 6 7 8 9 10; do
        if curl -fsS --max-time 2 http://127.0.0.1:8787/api/health 2>/dev/null | grep -q '"ok": true'; then
            healthy=0
            break
        fi
        sleep 1
    done
    [ "$healthy" -eq 0 ] || { journalctl -u continentpanel -n 15 --no-pager 2>/dev/null || true; die "Le panel ne repond pas sur 127.0.0.1:8787."; }
    ok "Panel actif (127.0.0.1:8787), identifiants : /opt/continent_panel/credentials.txt (root, 600)."
}

setup_bot() {
    systemctl daemon-reload >/dev/null 2>&1 || true
    if [ -f /etc/continent_bot/config.json ] && grep -q '"bot_token"' /etc/continent_bot/config.json 2>/dev/null; then
        systemctl enable continentbot >/dev/null 2>&1 || true
        systemctl restart continentbot >/dev/null 2>&1 || warn "Le bot Telegram n'a pas demarre."
        ok "Bot Telegram configure : service continentbot actif."
    else
        systemctl disable continentbot >/dev/null 2>&1 || true
        info "Bot Telegram non configure (token absent). Lancez 'continent_bot_panel' ou menu > Bot Telegram."
        ok "Unite continentbot installee, en attente de configuration."
    fi
}

activate_services() {
    info "Activation des services et taches planifiees..."
    systemctl daemon-reload >/dev/null 2>&1 || true
    systemctl enable --now continent-auto-update.timer >/dev/null 2>&1 || warn "Timer de mise a jour non active."
    systemctl enable --now continent-license.timer >/dev/null 2>&1 || warn "Timer de licence non active."
    systemctl enable xray nginx dropbear stunnel5 proxy >/dev/null 2>&1 || true
    systemctl restart xray >/dev/null 2>&1 || warn "xray n'a pas redemarre."
    systemctl restart nginx >/dev/null 2>&1 || warn "nginx n'a pas redemarre."
    mkdir -p /etc/cron.d
    cat > /etc/cron.d/continent <<EOF
# CONTINENT TUNNEL : expiration des comptes et quotas (23h55)
55 23 * * * root /usr/bin/python3 ${CLI} expire >/var/log/continent-expiry.log 2>&1
EOF
    chmod 644 /etc/cron.d/continent
    systemctl reload cron >/dev/null 2>&1 || systemctl restart cron >/dev/null 2>&1 || true
    ok "Services actifs, timers auto-update et licence actifs, menu SSH automatique installe."
}

# ---------------------------------------------------------------------------
# Verification finale + affichage
# ---------------------------------------------------------------------------
final_verify() {
    info "Controle final de l'installation..."
    local failures=()
    command -v nginx >/dev/null 2>&1 && nginx -t >/dev/null 2>&1 || failures+=("nginx -t invalide")
    systemctl is-active --quiet xray || failures+=("service xray inactif")
    systemctl is-active --quiet nginx || failures+=("service nginx inactif")
    systemctl is-active --quiet continentpanel || failures+=("service continentpanel inactif")
    xray run -test -config /etc/xray/config.json >/dev/null 2>&1 || failures+=("configuration Xray invalide")
    "$PY" "$CLI" cert status >/dev/null 2>&1 || failures+=("certificat TLS invalide")
    "$PY" "$CLI" license status >/dev/null 2>&1 || failures+=("licence invalide")
    local dom_set
    dom_set=$("$PY" "$CLI" domain 2>/dev/null | tr -d '\r\n')
    [ "$dom_set" = "$DOMAIN" ] || failures+=("domaine en base different de $DOMAIN")
    local https_code
    https_code=$(curl -s -o /dev/null -w '%{http_code}' --max-time 8 --resolve "${DOMAIN}:443:127.0.0.1" "https://${DOMAIN}/panel/api/health" 2>/dev/null || true)
    [ "$https_code" = "200" ] || failures+=("panel HTTPS local non accessible (code ${https_code:-aucun})")
    [ -f /opt/continent_panel/credentials.txt ] || failures+=("fichier identifiants panel absent")
    [ -f /etc/profile.d/continent-menu.sh ] || failures+=("menu SSH automatique absent")
    if [ ${#failures[@]} -gt 0 ]; then
        local f
        for f in "${failures[@]}"; do warn "ECHEC CONTROLE : $f"; done
        die "Controles finaux en echec (${#failures[@]}). Corrigez puis relancez les controles."
    fi
    ok "Controles critiques reussis (nginx, xray, panel, certificat, licence, domaine, HTTPS local)."
    if [ -f "$TMP/core/validator.sh" ]; then
        info "Validation detaillee (non bloquante) :"
        bash "$TMP/core/validator.sh" || true
    fi
}

summary() {
    clear
    box_top
    box_center "INSTALLATION TERMINEE"
    box_line ""
    box_line "  Domaine   : ${DOMAIN}"
    box_line "  IP VPS    : ${MYIP}"
    box_line "  Panel     : https://${DOMAIN}/panel/"
    box_line "  Compte    : admin (identifiants : /opt/continent_panel/credentials.txt)"
    box_line "  Terminal  : continent   (ou menu)"
    box_line "  Bot       : continent_bot_panel  (menu > Bot Telegram)"
    box_line "  Licence   : ${LICENSE_KEY:0:5}-*****-*****-*****-${LICENSE_KEY: -5}"
    box_line "  Expire le : ${LICENSE_EXPIRES} (${LICENSE_DAYS} jours)"
    box_line "  Version   : $(cat /opt/continent/VERSION 2>/dev/null || echo inconnue)"
    box_line "  MAJ auto  : timer systemd continent-auto-update (30 min)"
    box_line "  Menu SSH  : automatique (desactiver : touch /etc/continent/no-auto-menu)"
    box_line "  Sauvegardes : /var/backups/continent"
    box_line "  Auto Script By Continent Team - PPS TECH"
    box_bottom
}

main() {
    [ "$(id -u)" -eq 0 ] || { echo "Lancez en root."; exit 1; }
    step 1 "Initialisation"
    check_os
    check_virt
    show_terms

    step 2 "Verification des prerequis"
    preflight

    step 3 "Validation de la licence (source centrale signee)"
    ask_license
    ok "Licence validee pour la cle ${LICENSE_KEY:0:5}-*****-*****-*****-${LICENSE_KEY: -5}."
    activate_license

    step 4 "Verification de l'IP autorisee"
    local _ip _allowed
    _ip=$("$PY" -c 'import json,sys; print(json.load(open(sys.argv[1])).get("ip") or "inconnue")' "$TMP/lic.json")
    _allowed=$("$PY" -c 'import json,sys; print(", ".join(json.load(open(sys.argv[1])).get("ips") or []))' "$TMP/lic.json")
    ok "IP $MYIP autorisee (IP de la licence : $_ip ; IP autorisees : $_allowed)."

    step 5 "Verification de l'expiration"
    ok "Licence valide jusqu'au ${LICENSE_EXPIRES} (${LICENSE_DAYS} jours restants)."

    step 6 "Demande du domaine"
    ask_domain

    step 7 "Verification DNS"
    ok "Domaine $DOMAIN enregistre (A -> $MYIP verifie ou force)."

    step 8 "Configuration reseau"
    install_repo_config
    setup_host_time

    step 9 "Installation des dependances"
    install_dependencies

    step 10 "Installation des moteurs"
    run_engines

    step 11 "Installation du backend, du terminal, du panel et du bot"
    install_code

    step 12 "Initialisation de la base de donnees"
    init_database

    step 13 "Configuration SSL"
    configure_ssl

    step 14 "Configuration des protocoles"
    configure_protocols

    step 15 "Configuration des ports"
    configure_ports

    step 16 "Configuration du pare-feu"
    configure_firewall

    step 17 "Installation du panel"
    start_panel

    step 18 "Installation du bot"
    setup_bot

    step 19 "Configuration des services"
    activate_services

    step 20 "Verification finale"
    final_verify

    step 21 "Affichage des informations du panel"
    summary
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then
    main "$@"
fi
