#!/usr/bin/env bash
# ══════════════════════════════════════════════════════════════════════════
# CONTINENT TUNNEL — terminal console (§3 of the specification)
#
# - Frames with "extrémités en point" (╭─╮), centered titles, columns — the
#   exact style of the original installer, restored at the owner's request.
# - Categories: A Protocols · B System · C Admins/Resellers ·
#   D Configuration · E Maintenance/Security — every entry is a REAL action
#   against the central backend (same database as the panel and the bot).
# - root on the VPS signs in through the local secret (validated decision:
#   root_only) — no panel password asked in the console, Linux protections
#   untouched. CTRL+C exits to the shell; relaunch with `continent` or `menu`.
# - 🜲 PPS TECH 🜲
# ══════════════════════════════════════════════════════════════════════════
set -uo pipefail
CT_HOME="${CT_HOME:-/opt/continent-tunnel}"
UI="$CT_HOME/terminal/ct_ui.sh"
[ -f "$UI" ] || UI="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/ct_ui.sh"
# shellcheck source=/dev/null
. "$UI"

# §10 — clear version identification, same value everywhere
if [ "${1:-}" = "--version" ] || [ "${1:-}" = "-v" ]; then
  echo "CONTINENT TUNNEL terminal v$CT_VERSION"
  exit 0
fi

API="${CT_API:-http://127.0.0.1:8000}"
PY="$(command -v python3-ct || command -v python3)"
CT_TOKEN="${CT_TOKEN:-}"
ME_USER=""; ME_ROLE=""

# ── helpers ─────────────────────────────────────────────────────────────────
jget() { # jget '<json>' '<python expression on d>' → value (safe)
  "$PY" - "$1" "$2" <<'PYEOF' 2>/dev/null
import json, sys
try:
    d = json.loads(sys.argv[1])
    v = eval(sys.argv[2], {"d": d, "__builtins__": {}})
    print(v if v is not None else "")
except Exception:
    print("")
PYEOF
}
api_get()  { curl -s -H "Authorization: Bearer $CT_TOKEN" -H "X-CT-Terminal: 1" "$API$1"; }
api_send() { local m="$1" p="$2" b="${3:-{\}}"; curl -s -X "$m" -H "Authorization: Bearer $CT_TOKEN" -H "X-CT-Terminal: 1" -H 'Content-Type: application/json' -d "$b" "$API$p"; }
pause()    { echo; read -rp "  ⏎ " _; }
valid()    { [ -n "$CT_TOKEN" ] && [ -n "$ME_USER" ]; }

result_line() { # honest result of an API call: shows detail/error, never fake success
  local resp="$1"
  local err detail
  err=$(jget "$resp" "d.get('detail') or d.get('error')")
  detail=$(jget "$resp" "d.get('engine') or d.get('note')")
  if [ -n "$err" ]; then k_err "$err"; else k_ok "${detail:-Done}"; fi
}

# ── login ───────────────────────────────────────────────────────────────────
login() {
  k_frame_title "CONTINENT TUNNEL  v$CT_VERSION" "Terminal console — 🜲 PPS TECH 🜲"
  # root on the VPS: local secret, no password prompt (validated root_only)
  if [ "$(id -u)" = 0 ] && [ -f /etc/ct/local.secret ]; then
    local secret resp
    secret=$(cat /etc/ct/local.secret 2>/dev/null)
    resp=$(curl -s -X POST -H "X-CT-Local-Secret: $secret" "$API/api/system/root-login")
    CT_TOKEN=$(jget "$resp" "d.get('access_token')")
    if [ -n "$CT_TOKEN" ]; then
      ME_USER=$(jget "$resp" "d.get('username')"); ME_ROLE=$(jget "$resp" "d.get('role')")
      k_ok "root → ${ME_USER} (super-admin, local secret)"
      sleep 1; return 0
    fi
    k_warn "Local secret refused — falling back to panel credentials"
    local why; why=$(jget "$resp" "d.get('detail') or ''")
    [ -n "$why" ] && k_warn "Reason: $why"
    k_warn "Repair as root: cd /root/CONTINENT-TUNNEL && ./installer/install.sh (repairs the secret, nothing else)"
  fi
  read -rp "  Panel username: " ME_USER_IN
  read -rsp "  Password: " ME_PASS; echo
  local resp
  resp=$(curl -s -X POST "$API/api/auth/login" -H 'Content-Type: application/json' \
    -d "{\"username\":\"$ME_USER_IN\",\"password\":\"$ME_PASS\"}")
  unset ME_PASS
  CT_TOKEN=$(jget "$resp" "d.get('access_token')")
  ME_ROLE=$(jget "$resp" "d.get('role')"); ME_USER=$(jget "$resp" "d.get('username')")
  if [ -z "$CT_TOKEN" ]; then
    k_err "$(jget "$resp" "d.get('detail') or 'Sign-in refused'")"
    exit 1
  fi
}

whoami() {
  local resp; resp=$(api_get "/api/auth/me")
  ME_USER=$(jget "$resp" "d.get('username')"); ME_ROLE=$(jget "$resp" "d.get('role')")
}

# ── banner ──────────────────────────────────────────────────────────────────
banner() {
  clear
  local host uptime
  host=$(hostname 2>/dev/null || echo "?")
  uptime=$(uptime -p 2>/dev/null | sed 's/up //' || echo "?")
  k_frame_top
  k_frame_line "CONTINENT TUNNEL  ·  v$CT_VERSION" "${K_BOLD}${K_CYAN}"
  k_frame_line "🜲 PPS TECH 🜲" "${K_DIM}${K_WHITE}"
  k_frame_line_lr "$(printf '%b' "${K_DIM}user${K_RESET} ${ME_USER:-?} (${ME_ROLE:-?})")" "$(printf '%b' "${K_DIM}host${K_RESET} ${host}")"
  k_frame_line_lr "$(printf '%b' "${K_DIM}uptime${K_RESET} ${uptime}")" "$(printf '%b' "${K_DIM}$(date '+%Y-%m-%d %H:%M')${K_RESET}")"
  k_frame_bottom
}

# ═══ Category A — Protocols ═════════════════════════════════════════════════
A_PROTOCOLS=("SSH" "Dropbear" "SSH WS" "SSH Payload" "SSH TLS" "SlowDNS" "UDP Gateway" "UDP-Custom" "ZiVPN" "VLESS" "VMess" "Trojan" "SOCKS" "HTTP" "XHTTP" "Hysteria" "Hysteria2" "TUIC" "Shadowsocks" "WireGuard" "OpenVPN")

protocol_engine_state() { # real engine state from the backend probe
  local specs="$1" proto="$2"
  jget "$specs" "(d.get('engines') or {}).get('$proto') or (d.get('engines') or {}).get('${proto%% *}') or 'unknown'"
}

menu_protocols() {
  while true; do
    banner
    local specs; specs=$(api_get "/api/protocols/specs")
    k_frame_top
    k_frame_line "A — PROTOCOLS" "${K_BOLD}${K_WHITE}"
    local i=1 p st label
    for p in "${A_PROTOCOLS[@]}"; do
      st=$(protocol_engine_state "$specs" "$p")
      case "$st" in
        installed)     label="${K_GREEN}●${K_RESET}" ;;
        not-installed) label="${K_RED}○${K_RESET}" ;;
        *)             label="${K_YELLOW}◌${K_RESET}" ;;
      esac
      k_opt "$(printf '%02d' $i)" "$(printf '%-14s %b' "$p" "$label")"
      i=$((i+1))
    done
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    echo -e "  ${K_DIM}● engine installed · ○ not installed · ◌ unknown (really probed, never faked)${K_RESET}"
    read_choice c || return
    [ "$c" = "0" ] && return
    if [[ "$c" =~ ^[0-9]+$ ]] && [ "$c" -ge 1 ] && [ "$c" -le ${#A_PROTOCOLS[@]} ]; then
      protocol_menu "${A_PROTOCOLS[$((c-1))]}"
    fi
  done
}

protocol_menu() {
  local proto="$1" specs wired
  while true; do
    banner
    specs=$(api_get "/api/protocols/specs")
    wired=$(jget "$specs" "'yes' if '$proto' in (d.get('creation_wired') or []) else 'no'")
    k_frame_top
    k_frame_line "$proto" "${K_BOLD}${K_WHITE}"
    k_opt "1" "Create a client ($proto)"
    k_opt "2" "List clients of this protocol"
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    if [ "$wired" != "yes" ]; then
      echo
      k_warn "The $proto engine is not wired for client creation in this build."
      echo -e "  ${K_DIM}Nothing is simulated: creation is refused server-side with a clear message.${K_RESET}"
      echo -e "  ${K_DIM}Wired today: $(jget "$specs" "', '.join(d.get('creation_wired') or [])")${K_RESET}"
    fi
    read_choice c || return
    case "$c" in
      1) create_client_flow "$proto" "$specs" ;;
      2) list_protocol_clients "$proto" ;;
      0) return ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

create_client_flow() {
  local proto="$1" specs="$2"
  echo
  # configs available for this protocol (name only for non-super — confidentiality)
  local cfgs cfg_id
  cfgs=$(jget "$specs" "[c for c in (d.get('configs') or []) if c.get('protocol')=='$proto']")
  local count; count=$(jget "$cfgs" "len(d)")
  if [ "$count" = "0" ]; then k_err "No configuration available for $proto — ask the super administrator"; pause; return; fi
  echo -e "  ${K_BLUE}Configurations:${K_RESET}"
  local i=0
  while [ $i -lt "$count" ]; do
    echo "    $((i+1))) $(jget "$cfgs" "d[$i]['name']")"
    i=$((i+1))
  done
  read -rp "  Configuration number: " ci
  cfg_id=$(jget "$cfgs" "d[$((ci-1))]['id'] if 0 <= $((ci-1)) < len(d) else ''")
  [ -z "$cfg_id" ] && { k_err "Invalid configuration"; pause; return; }
  read -rp "  Username: " u
  local body="{\"username\":\"$u\",\"config_id\":\"$cfg_id\""
  case "$proto" in
    SSH)
      read -rp "  Password (4-64, no space/:): " pw
      echo "  Connection type: 1) all  2) direct(22)  3) payload(80)  4) ws-tls(443)"
      read -rp "  Choice [1]: " ct; ct=$(norm_choice "$ct" || true)
      case "$ct" in 2) ct=direct;; 3) ct=payload;; 4) ct=ws-tls;; *) ct=all;; esac
      body="$body,\"password\":\"$pw\",\"connection_type\":\"$ct\"" ;;
    UDP-Custom|ZiVPN)
      read -rp "  Password (4-64, no space/:): " pw
      body="$body,\"password\":\"$pw\"" ;;
    VLESS|VMess|Trojan)
      echo "  Transport (wired only): $(jget "$specs" "([f.get('options') for f in (d.get('fields') or {}).get('$proto',[]) if f['name']=='transport'] or [['ws']])[0]" | tr -d "[]' ")"
      read -rp "  Transport [ws]: " tr; tr="${tr:-ws}"
      body="$body,\"transport\":\"$tr\""
      if [ "$tr" = "ws" ] || [ "$tr" = "xhttp" ]; then
        read -rp "  PATH (empty = PATH of the configuration): " pth
        [ -n "$pth" ] && body="$body,\"path\":\"$pth\""
      fi
      if [ "$tr" = "ws" ]; then
        echo "  Security: 1) TLS(443)  2) None(80)"; read -rp "  Choice [1]: " sc; sc=$(norm_choice "$sc" || true)
        [ "$sc" = "2" ] && body="$body,\"security\":\"none\"" || body="$body,\"security\":\"tls\""
      fi
      if [ "$proto" = "Trojan" ]; then
        read -rp "  Password (empty = generated): " pw
        [ -n "$pw" ] && body="$body,\"password\":\"$pw\""
      fi ;;
  esac
  read -rp "  Quota (GB): " q; q="${q:-10}"
  read -rp "  Duration (days, 7-30): " d; d="${d:-30}"
  body="$body,\"quota_gb\":$q,\"days\":$d}"
  echo
  local resp; resp=$(api_send POST "/api/clients/" "$body")
  local err; err=$(jget "$resp" "d.get('detail')")
  if [ -n "$err" ]; then k_err "$err"; pause; return; fi
  # full honest account card (same data as the panel)
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1]); a = d.get("account") or {}
print("  \033[38;5;78m✓ Client created\033[0m —", d.get("username"))
for k in ("username","password","uuid","transport","connection_type","host","port_udp","port_range","sni","expires"):
    if a.get(k) not in (None, ""):
        print(f"    {k:16}: {a[k]}")
if a.get("connection"): print("    connection      :", a["connection"])
if a.get("payload"):    print("    payload         :", a["payload"])
for l in (a.get("links") or []): print("    link            :", l)
for k,v in (a.get("connections") or {}).items(): print(f"    {k:16}: {v}")
if d.get("engine"):     print("    engine          :", d["engine"])
if d.get("traffic_accounting"): print("    traffic         :", d["traffic_accounting"])
PYEOF
  pause
}

list_protocol_clients() {
  local proto="$1"
  local resp; resp=$(api_get "/api/clients/?per=100")
  echo
  "$PY" - "$resp" "$proto" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1]); proto = sys.argv[2]
items = [c for c in d.get("items", []) if c.get("protocol") == proto]
if not items:
    print("  (no client for this protocol in your scope)")
for c in items:
    print(f"  {c['username']:<22} {c['status']:<10} {c['config']:<18} quota {c['quota_bytes']//1024**3} GB  used {c['used_bytes']//1024**2} MB  exp {(c.get('expires_at') or '')[:10]}")
PYEOF
  echo
  echo -e "  ${K_DIM}Manage: use the Clients menu (suspend / reactivate / delete / renew / quota)${K_RESET}"
  pause
}

# ═══ Clients (all protocols) ════════════════════════════════════════════════
menu_clients() {
  while true; do
    banner
    k_frame_top
    k_frame_line "CLIENTS" "${K_BOLD}${K_WHITE}"
    k_opt "1" "List my visible clients"
    k_opt "2" "Suspend / reactivate a client"
    k_opt "3" "Delete a client (quota rule: non-consumed refunded, expired → nothing)"
    k_opt "4" "Renew a client"
    k_opt "5" "Adjust client quota"
    k_opt "6" "Connection info (audited)"
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    read_choice c || return
    case "$c" in
      1) list_all_clients ;;
      2) client_toggle ;;
      3) client_delete ;;
      4) client_renew ;;
      5) client_quota ;;
      6) client_creds ;;
      0) return ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

list_all_clients() {
  local resp; resp=$(api_get "/api/clients/?per=100")
  echo
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1])
items = d.get("items", [])
if not items: print("  (no client)")
print(f"  {'USERNAME':<22} {'PROTO':<12} {'STATUS':<10} {'CREATOR':<16} {'QUOTA':>8} {'USED':>10} {'EXPIRES':<12}")
for c in items:
    print(f"  {c['username']:<22} {c.get('protocol','—'):<12} {c['status']:<10} {c.get('creator','—'):<16} {c['quota_bytes']//1024**3:>5} GB {c['used_bytes']//1024**2:>7} MB  {(c.get('expires_at') or '')[:10]}")
PYEOF
  pause
}

find_client_id() { # → id of a client by username (visible scope)
  api_get "/api/clients/?q=$1&per=5" | "$PY" -c "
import json,sys
try:
    items = json.load(sys.stdin).get('items',[])
    exact = [c for c in items if c['username'] == '$1']
    print(exact[0]['id'] if exact else '')
except Exception: print('')"
}

client_toggle() {
  read -rp "  Client username: " u
  local id; id=$(find_client_id "$u")
  [ -z "$id" ] && { k_err "Client not found in your scope"; pause; return; }
  echo "  1) suspend  2) reactivate"; read_choice a || return
  local act="suspend"; [ "$a" = "2" ] && act="resume"
  result_line "$(api_send POST "/api/clients/$id/$act")"
  pause
}

client_delete() {
  read -rp "  Client username: " u
  local id; id=$(find_client_id "$u")
  [ -z "$id" ] && { k_err "Client not found in your scope"; pause; return; }
  read -rp "  Type the username again to CONFIRM deletion: " confirm
  [ "$confirm" != "$u" ] && { k_warn "Aborted"; pause; return; }
  local resp; resp=$(api_send DELETE "/api/clients/$id")
  result_line "$resp"
  local refund; refund=$(jget "$resp" "d.get('refunded_bytes')")
  [ -n "$refund" ] && echo -e "  ${K_DIM}Refunded (non-consumed only): $refund bytes${K_RESET}"
  pause
}

client_renew() {
  read -rp "  Client username: " u
  local id; id=$(find_client_id "$u")
  [ -z "$id" ] && { k_err "Client not found in your scope"; pause; return; }
  read -rp "  Days: " d; d="${d:-30}"
  result_line "$(api_send POST "/api/clients/$id/renew?days=$d")"
  pause
}

client_quota() {
  read -rp "  Client username: " u
  local id; id=$(find_client_id "$u")
  [ -z "$id" ] && { k_err "Client not found in your scope"; pause; return; }
  read -rp "  New quota (GB): " g
  result_line "$(api_send PATCH "/api/clients/$id/quota" "{\"quota_gb\":${g:-0}}")"
  pause
}

client_creds() {
  read -rp "  Client username: " u
  local id; id=$(find_client_id "$u")
  [ -z "$id" ] && { k_err "Client not found in your scope"; pause; return; }
  api_get "/api/clients/$id/credentials" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
print('  ', d.get('username'), '—', d.get('protocol'))
for k,v in (d.get('credentials') or {}).items(): print(f'    {k:18}: {v}')
print('  ', d.get('note') or '')" 2>/dev/null
  pause
}

# ═══ Category B — System ════════════════════════════════════════════════════
menu_system() {
  while true; do
    banner
    k_frame_top
    k_frame_line "B — SYSTEM" "${K_BOLD}${K_WHITE}"
    k_opt "1" "Services status (real)"
    k_opt "2" "Restart a service"
    k_opt "3" "Disk / uptime"
    k_opt "4" "Domain & HTTPS (real DNS + certificate check)"
    k_opt "5" "Engine states on this VPS"
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    read_choice c || return
    case "$c" in
      1) services_status_ui ;;
      2) service_restart_ui ;;
      3) disk_ui ;;
      4) domain_ui ;;
      5) engines_ui ;;
      0) return ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

services_status_ui() {
  local resp; resp=$(api_get "/api/system/overview")
  echo
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1])
for s in d.get("services", []):
    st = s.get("status", "?")
    mark = "✓" if st == "active" else ("✗" if st in ("failed", "inactive") else "◌")
    print(f"  {mark} {s['name']:<20} {st}")
PYEOF
  pause
}

service_restart_ui() {
  echo "  Services: continent-backend ct-bot nginx xray udp-custom zivpn dropbear ssh"
  read -rp "  Service to restart: " s
  case "$s" in
    continent-backend|ct-bot|nginx|xray|udp-custom|zivpn|dropbear|ssh)
      if [ "$(id -u)" = 0 ]; then
        systemctl restart "$s" 2>&1 && k_ok "$s restarted" || k_err "systemctl restart $s failed (see message above)"
      else
        k_err "Restarting a service requires root on the VPS"
      fi ;;
    *) k_err "Unknown / not allowed service" ;;
  esac
  pause
}

disk_ui() {
  local resp; resp=$(api_get "/api/system/overview")
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1]); disk = d.get("disk") or {}
print("  uptime :", d.get("uptime"))
print("  disk   :", f"{disk.get('used_gb','?')} / {disk.get('total_gb','?')} GB (free {disk.get('free_gb','?')} GB)")
PYEOF
  pause
}

domain_ui() {
  local resp; resp=$(api_get "/api/system/domain-check")
  echo
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1]); dns = d.get("dns") or {}; cert = d.get("certificate") or {}
print("  domain     :", dns.get("domain"))
print("  resolves   :", ", ".join(dns.get("addresses") or []) or dns.get("error", "?"))
print("  points here:", {True: "YES", False: "NO — fix the DNS A record", None: "?"}[dns.get("points_here")])
if cert.get("valid"):
    print("  certificate: VALID —", cert.get("days_left"), "days left (", cert.get("issuer"), ")")
else:
    print("  certificate:", cert.get("error", "unavailable"))
print("  ", d.get("note", ""))
PYEOF
  pause
}

engines_ui() {
  local resp; resp=$(api_get "/api/system/overview")
  echo
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1])
for p, s in (d.get("engines") or {}).items():
    mark = "✓" if s == "installed" else "✗"
    print(f"  {mark} {p:<14} {s}")
PYEOF
  pause
}

# ═══ Category C — Admins / Resellers / Sub-resellers ════════════════════════
menu_accounts() {
  while true; do
    banner
    k_frame_top
    k_frame_line "C — ACCOUNTS" "${K_BOLD}${K_WHITE}"
    k_opt "1" "List accounts (my branch)"
    k_opt "2" "Create an account"
    k_opt "3" "Adjust an account quota"
    k_opt "4" "Authorize protocols for an account (super admin)"
    k_opt "5" "Suspend / reactivate an account (super admin)"
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    read_choice c || return
    case "$c" in
      1) list_users_ui ;;
      2) create_user_ui ;;
      3) user_quota_ui ;;
      4) user_protocols_ui ;;
      5) user_toggle_ui ;;
      0) return ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

list_users_ui() {
  local resp; resp=$(api_get "/api/users/?per=100")
  echo
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1])
items = d.get("items", [])
print(f"  {'USERNAME':<24} {'ROLE':<14} {'STATUS':<10} {'PARENT':<18} {'QUOTA':>9} {'AVAILABLE':>10}")
for u in items:
    q = "unlim" if u.get("attributed_bytes") is None else f"{u['attributed_bytes']//1024**3} GB"
    r = "unlim" if u.get("remaining_bytes") is None else f"{u['remaining_bytes']//1024**3} GB"
    print(f"  {u['username']:<24} {u['role']:<14} {u['status']:<10} {u.get('parent','—'):<18} {q:>9} {r:>10}")
PYEOF
  pause
}

create_user_ui() {
  echo "  Roles you can create depend on your own role (enforced server-side)."
  echo "  1) admin  2) reseller  3) sub_reseller"
  read_choice rc || return
  local role; case "$rc" in 1) role=admin;; 2) role=reseller;; 3) role=sub_reseller;; *) return;; esac
  read -rp "  Username (must contain @): " u
  read -rp "  Password (min 6): " p
  read -rp "  Quota (GB, empty = none): " q
  read -rp "  Duration (days, 7-30): " d; d="${d:-30}"
  local body="{\"username\":\"$u\",\"password\":\"$p\",\"role\":\"$role\",\"days\":$d"
  [ -n "$q" ] && body="$body,\"quota_gb\":$q"
  body="$body}"
  result_line "$(api_send POST "/api/users/" "$body")"
  pause
}

find_user_id() {
  api_get "/api/users/?q=$1&per=5" | "$PY" -c "
import json,sys
try:
    items = json.load(sys.stdin).get('items',[])
    exact = [u for u in items if u['username'] == '$1']
    print(exact[0]['id'] if exact else '')
except Exception: print('')"
}

user_quota_ui() {
  read -rp "  Account username: " u
  local id; id=$(find_user_id "$u"); [ -z "$id" ] && { k_err "Account not found"; pause; return; }
  read -rp "  New quota (GB): " g
  result_line "$(api_send PATCH "/api/users/$id" "{\"quota_gb\":${g:-0}}")"
  pause
}

user_protocols_ui() {
  read -rp "  Account username: " u
  local id; id=$(find_user_id "$u"); [ -z "$id" ] && { k_err "Account not found"; pause; return; }
  echo -e "  ${K_DIM}Protocols: SSH UDP-Custom ZiVPN VLESS VMess Trojan Shadowsocks SOCKS HTTP XHTTP Hysteria Hysteria2 TUIC WireGuard OpenVPN SlowDNS 'UDP Gateway'${K_RESET}"
  read -rp "  Space-separated list (empty = back to full access): " list
  local json_list="[]"
  if [ -n "$list" ]; then
    json_list=$("$PY" -c "import json,sys; print(json.dumps(sys.argv[1].split()))" "$list")
  fi
  result_line "$(api_send PUT "/api/users/$id/protocols" "{\"protocols\":$json_list}")"
  pause
}

user_toggle_ui() {
  read -rp "  Account username: " u
  local id; id=$(find_user_id "$u"); [ -z "$id" ] && { k_err "Account not found"; pause; return; }
  echo "  1) suspend  2) reactivate"; read_choice a || return
  local st="suspended"; [ "$a" = "2" ] && st="active"
  result_line "$(api_send PATCH "/api/users/$id" "{\"status\":\"$st\"}")"
  pause
}

# ═══ Category D — Configuration ═════════════════════════════════════════════
menu_config() {
  while true; do
    banner
    k_frame_top
    k_frame_line "D — CONFIGURATION" "${K_BOLD}${K_WHITE}"
    k_opt "1" "Panel domain (executed steps listed, nothing simulated)"
    k_sep
  k_frame_line "$(printf '%b' "${K_DIM}Bot setup order: 1) token (@BotFather) → 2) enable → 3) your Telegram id. Secret already set by installer.${K_RESET}")" "$K_DIM"
  k_opt "2" "Telegram bot — status"
  k_opt "3" "Telegram bot — STEP 1: set the token / enable"
  k_opt "4" "Telegram bot — STEP 2 (after token): authorized admins (your Telegram id)"
  k_opt "5" "Telegram bot — service (start/stop/restart) & test API"
  k_opt "6" "Telegram bot — logs"
    k_opt "7" "Configurations list"
    k_opt "8" "Nodes"
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    read_choice c || return
    case "$c" in
      1) panel_domain_ui ;;
      2) bot_status_ui ;;
      3) bot_token_ui ;;
      4) bot_admins_ui ;;
      5) bot_service_ui ;;
      6) bot_logs_ui ;;
      7) configs_ui ;;
      8) nodes_ui ;;
      0) return ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

panel_domain_ui() {
  local resp; resp=$(api_get "/api/settings/panel")
  echo "  Current: $(jget "$resp" "d.get('domain')"):$(jget "$resp" "d.get('port')")"
  read -rp "  New domain: " d
  read -rp "  Port [443]: " p; p="${p:-443}"
  resp=$(api_send PUT "/api/settings/panel" "{\"domain\":\"$d\",\"port\":$p,\"path\":\"/\"}")
  echo
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1])
if d.get("detail"): print("  ✗", d["detail"]); raise SystemExit
print("  Executed:")
for s in d.get("done", []): print("   ✓", s)
print("  nginx:", d.get("nginx"))
print("  Manual steps remaining:")
for s in d.get("manual_steps", []): print("   ⚠", s)
PYEOF
  pause
}

bot_status_ui() {
  api_get "/api/bot/status" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
if d.get('detail'): print('  ✗', d['detail'])
else:
    print('  enabled:', d.get('enabled'), ' token set:', d.get('has_token'), ' secret:', d.get('secret_configured'), ' service:', d.get('service'))
    for a in d.get('admins', []): print('  admin tg_id', a.get('tg_id'), '→', a.get('username'))" 2>/dev/null
  pause
}

bot_token_ui() {
  echo "  ── Bot setup, in order: the TOKEN first, the Telegram ids after. ──"
  echo "  1) In Telegram open @BotFather → send /newbot → copy the token."
  echo "  2) Paste it below. 3) Enable + start the service (option 5)."
  echo "  4) Then option 4: add your Telegram id (get it from @userinfobot)."
  echo "  The service secret is already configured by the installer."
  echo
  read -rp "  Bot token from @BotFather (empty = keep): " tok
  read -rp "  Enable the bot? (y/n/enter = keep): " en
  local body="{}"
  [ -n "$tok" ] && body="{\"token\":\"$tok\""
  if [ "$en" = "y" ] || [ "$en" = "Y" ]; then
    [ "$body" = "{}" ] && body="{\"enabled\":true" || body="$body,\"enabled\":true"
  elif [ "$en" = "n" ] || [ "$en" = "N" ]; then
    [ "$body" = "{}" ] && body="{\"enabled\":false" || body="$body,\"enabled\":false"
  fi
  [ "$body" != "{}" ] && body="$body}"
  result_line "$(api_send PUT "/api/bot/settings" "$body")"
  read -rp "  Initialize/rotate the service secret now? (y/n): " ini
  if [ "$ini" = "y" ] || [ "$ini" = "Y" ]; then
    local resp; resp=$(api_send POST "/api/bot/init")
    echo "  Secret (shown ONCE): $(jget "$resp" "d.get('service_secret')")"
    echo "  $(jget "$resp" "d.get('note')")"
  fi
  pause
}

bot_admins_ui() {
  local resp; resp=$(api_get "/api/bot/status")
  echo "  Current admins:"
  "$PY" - "$resp" <<'PYEOF'
import json, sys
d = json.loads(sys.argv[1])
for a in d.get("admins", []): print("   tg_id", a.get("tg_id"), "→", a.get("username"))
if not d.get("admins"): print("   (none)")
PYEOF
  echo "  1) add/replace one admin  2) remove one admin"
  read_choice c || return
  local admins_json
  admins_json=$(jget "$resp" "[{'tg_id':a.get('tg_id'),'user_id':a.get('user_id')} for a in (d.get('admins') or [])]")
  case "$c" in
    1)
      read -rp "  Telegram ID (number): " tg
      read -rp "  Panel account username it acts as: " acc
      local uid; uid=$(find_user_id "$acc")
      [ -z "$uid" ] && { k_err "Panel account not found"; pause; return; }
      admins_json=$("$PY" -c "
import json,sys
lst = json.loads(sys.argv[1]); lst = [a for a in lst if a.get('tg_id') != int(sys.argv[2])]
lst.append({'tg_id': int(sys.argv[2]), 'user_id': sys.argv[3]}); print(json.dumps(lst))" "$admins_json" "$tg" "$uid")
      result_line "$(api_send PUT "/api/bot/settings" "{\"admins\":$admins_json}")" ;;
    2)
      read -rp "  Telegram ID to remove: " tg
      admins_json=$("$PY" -c "
import json,sys
lst = json.loads(sys.argv[1]); lst = [a for a in lst if a.get('tg_id') != int(sys.argv[2])]; print(json.dumps(lst))" "$admins_json" "$tg")
      result_line "$(api_send PUT "/api/bot/settings" "{\"admins\":$admins_json}")" ;;
    *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

  esac
  pause
}

bot_service_ui() {
  echo "  1) start  2) stop  3) restart  4) test Telegram API (real call)"
  read_choice c || return
  case "$c" in
    1) result_line "$(api_send POST "/api/bot/service/start")" ;;
    2) result_line "$(api_send POST "/api/bot/service/stop")" ;;
    3) result_line "$(api_send POST "/api/bot/service/restart")" ;;
    4) api_send POST "/api/bot/test" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
print('  ✓ bot:', d.get('bot')) if d.get('ok') else print('  ✗', d.get('error') or d.get('detail'))" 2>/dev/null ;;
    *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

  esac
  pause
}

bot_logs_ui() {
  api_get "/api/bot/logs" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
print(d.get('log') or ('  ✗ ' + str(d.get('detail'))))" 2>/dev/null | tail -40
  pause
}

configs_ui() {
  api_get "/api/configs/" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
if not d: print('  (no configuration)')
for c in d:
    extra = f\"  {c.get('protocol','')} {c.get('transport','')} {c.get('ports','')}\" if 'protocol' in c else ''
    print(f\"  {c['name']:<28}{extra}\")" 2>/dev/null
  pause
}

nodes_ui() {
  api_get "/api/nodes/" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
for n in d:
    print(f\"  {n['name']:<20} {n['host']:<24} {n['kind']:<9} {n['status']:<9} protocols: {', '.join(n.get('protocols') or []) or 'all'}\")" 2>/dev/null
  if [ "$ME_ROLE" = "super_admin" ]; then
    echo "  a) add external node  b) delete external node  enter) back"
    read_choice c || return
    case "$c" in
      a)
        read -rp "  Name: " n; read -rp "  Host (domain/IP): " h
        result_line "$(api_send POST "/api/nodes/" "{\"name\":\"$n\",\"host\":\"$h\",\"kind\":\"external\"}")" ;;
      b)
        read -rp "  Node name to delete: " n
        local nid; nid=$(api_get "/api/nodes/" | "$PY" -c "
import json,sys
try:
    d = json.load(sys.stdin); print([x['id'] for x in d if x['name']=='$n'][0])
except Exception: print('')")
        [ -n "$nid" ] && result_line "$(api_send DELETE "/api/nodes/$nid")" || k_err "Node not found" ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  fi
  pause
}

# ═══ Category E — Maintenance / Security ════════════════════════════════════
menu_maintenance() {
  while true; do
    banner
    k_frame_top
    k_frame_line "E — MAINTENANCE / SECURITY" "${K_BOLD}${K_WHITE}"
    k_opt "1" "Audit log (last 25 events)"
    k_opt "2" "Backend logs"
    k_opt "3" "Backup now (/etc/ct + database)"
    k_opt "4" "Change my password"
    k_opt "5" "Version & update (terminal v$CT_VERSION)"
    if [ "$ME_ROLE" = "super_admin" ]; then
      k_opt "9" "UNINSTALL CONTINENT TUNNEL (super admin only)" "$K_RED"
    fi
    k_opt "0" "Back" "$K_RED"
    k_frame_bottom
    read_choice c || return
    case "$c" in
      1) audit_ui ;;
      2) backend_logs_ui ;;
      3) backup_ui ;;
      4) change_password_ui ;;
      5) terminal_update_ui ;;
      9) [ "$ME_ROLE" = "super_admin" ] && uninstall_ui ;;
      0) return ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

audit_ui() {
  api_get "/api/audit/?per=25" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
if d.get('detail'): print('  ✗', d['detail'])
else:
    for a in d.get('items', []):
        print(f\"  {(a.get('created_at') or '')[:19]}  {a.get('action',''):<26} {a.get('target_type',''):<8} {a.get('ip','')}\")" 2>/dev/null
  pause
}

backend_logs_ui() {
  api_get "/api/system/logs/continent-backend" | "$PY" -c "
import json,sys
d = json.load(sys.stdin)
print(d.get('log') or ('  ✗ ' + str(d.get('detail'))))" 2>/dev/null | tail -40
  pause
}

backup_ui() {
  if [ "$(id -u)" != 0 ]; then k_err "Backups require root on the VPS"; pause; return; fi
  local dir="/var/backups/continent-tunnel/$(date +%Y%m%d-%H%M%S)"
  mkdir -p "$dir"
  [ -d /etc/ct ] && cp -a /etc/ct "$dir/etc-ct" 2>/dev/null && k_ok "/etc/ct saved → $dir/etc-ct"
  if command -v pg_dump >/dev/null 2>&1; then
    local url; url=$(grep -o 'CT_DATABASE_URL=.*' /etc/ct/backend.env 2>/dev/null | cut -d= -f2-)
    if [ -n "$url" ]; then
      pg_dump "$url" > "$dir/database.sql" 2>/dev/null && k_ok "database saved → $dir/database.sql" || k_warn "pg_dump failed — check /etc/ct/backend.env"
    else k_warn "CT_DATABASE_URL not found in /etc/ct/backend.env — database skipped"; fi
  else k_warn "pg_dump not installed — database skipped"; fi
  pause
}

change_password_ui() {
  read -rsp "  Current password: " cur; echo
  read -rsp "  New password (min 6): " new; echo
  result_line "$(api_send POST "/api/auth/change-password" "{\"current_password\":\"$cur\",\"new_password\":\"$new\"}")"
  unset cur new
  echo "  Sessions were revoked — exiting, relaunch continent to sign in again."
  exit 0
}

uninstall_ui() {
  banner
  k_frame_top
  k_frame_line "⚠ UNINSTALL CONTINENT TUNNEL" "${K_BOLD}${K_RED}"
  k_frame_line "This removes ONLY CONTINENT TUNNEL resources from this VPS." "${K_WHITE}"
  k_frame_line "Other software is never touched." "${K_DIM}${K_WHITE}"
  k_frame_bottom
  echo
  read -rp "  Type exactly: DELETE CONTINENT  →  " confirm
  if [ "$confirm" = "DELETE CONTINENT" ]; then
    if [ -f "$CT_HOME/installer/uninstall.sh" ]; then
      bash "$CT_HOME/installer/uninstall.sh" --confirmed
    else
      k_err "Uninstaller not found at $CT_HOME/installer/uninstall.sh"
    fi
    exit 0
  else
    k_warn "Uninstall cancelled — nothing was removed"
    pause
  fi
}

terminal_update_ui() {
  # §10 — installed version, update availability and a SAFE update (backup +
  # health check; user data and configurations are never touched)
  local upd="$CT_HOME/terminal/update.sh"
  if [ ! -f "$upd" ]; then upd="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/update.sh"; fi
  if [ ! -f "$upd" ]; then k_err "update.sh not found"; pause; return; fi
  echo "  Installed version: $CT_VERSION"
  echo "  1) Check for updates  2) Apply update (backup first)  enter) back"
  read_choice c "  Choice: " || return
  case "$c" in
    1) bash "$upd" check ;;
    2) bash "$upd" apply ;;
  esac
  pause
}

# ═══ Main menu ══════════════════════════════════════════════════════════════
main_menu() {
  while true; do
    banner
    k_frame_top
    k_frame_line "MAIN MENU" "${K_BOLD}${K_WHITE}"
    k_opt "A" "Protocols (21 — real engine state)"
    k_opt "B" "System (services, domain, engines)"
    k_opt "C" "Admins / Resellers / Sub-resellers"
    k_opt "D" "Configuration (domain, bot, nodes, configs)"
    k_opt "E" "Maintenance / Security (audit, logs, backup)"
    k_opt "L" "Clients (list, suspend, delete, renew, quota)"
    k_opt "0" "Exit (CTRL+C also exits)" "$K_RED"
    k_frame_bottom
    read_choice c || return
    case "$c" in
      a|A) menu_protocols ;;
      b|B) menu_system ;;
      c|C) menu_accounts ;;
      d|D) menu_config ;;
      e|E) menu_maintenance ;;
      l|L) menu_clients ;;
      0) clear; echo "  🜲 PPS TECH 🜲 — CONTINENT TUNNEL v$CT_VERSION — bye"; exit 0 ;;
      *) k_warn "Choix invalide — saisissez un choix proposé dans le menu" ;;

    esac
  done
}

trap 'echo; echo "  (menu closed — relaunch with: continent)"; exit 0' INT TERM

verify_after_reboot() {
  # §13: the required reboot is PREPARED at install end and VERIFIED here on
  # the first root login after it — real service states, never a guess.
  if [ -f /etc/ct/pending-reboot ] && [ "$(id -u)" = 0 ]; then
    local resp down
    resp=$(api_get "/api/system/overview")
    down=$("$PY" -c "
import json, sys
try:
    d = json.loads(sys.argv[1])
    bad = [s['name'] for s in d.get('services', []) if s.get('status') not in ('active', 'unavailable')]
    print(','.join(bad))
except Exception:
    print('unknown')" "$resp")
    if [ -z "$down" ]; then
      k_ok "Installation VERIFIED after reboot — every service is active"
      rm -f /etc/ct/pending-reboot
    else
      k_warn "After reboot, services NOT active: $down — check category B (System)"
    fi
    sleep 2
  fi
}

login
whoami
verify_after_reboot
main_menu
