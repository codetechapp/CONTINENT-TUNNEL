# CONTINENT TUNNEL — Audit complet (Étape 1)

**Date :** 2026-12-24
**Version auditée :** 1.4.0 (`docs/version`)
**Périmètre :** `CONTINENT_TUNNEL/` extrait de `CONTINENT_TUNNEL.zip` (7,8 Mo, 20 Mo décompressé)

## 1. Arborescence réelle

```
CONTINENT_TUNNEL/
├── pps.sh                  (527 lignes) installateur principal
├── README.md
├── core/  (15 .sh)         sshws, xray, vpn, setup_zivpn, setup_dns, setup_udp,
│                           hysteria2, tuic, wireguard, webpanel, bbr, blocker,
│                           license, ui, validator
├── menu/  (25 .sh + ppsbot.py 2004 lignes)
│                           menu, ssh, vless, vmess, trojan, socks, shadowsocks,
│                           vlesstls, zivpn, hysteria2, tuic, wireguard, dns,
│                           domain, iptools, status, port, log, netguard,
│                           pps_bot_panel, webpanel, webpanel-users, update,
│                           uninstall
├── module/                 config.json (Xray), nginx.conf, xray_config_full.json,
│                           *.py (xray_core, ssh_core, admin_core, system_core,
│                           zivpn_core, dropbear-ws, openvpn-wss), binaires
│                           (udp-custom, newudpgw, hosts.txt 13 Mo),
│                           webpanel/ (Node/Express + React/Vite)
└── docs/                   version, port_info, netguard.md
```

Total Bash/Python métier : **~9 486 lignes** (hors frontend React ~60 fichiers).

## 2. Rôle de chaque module (vérifié par lecture du code)

| Composant | Rôle réel | État |
|---|---|---|
| `pps.sh` | Orchestre l'installation : OS check, apt, banner, core/*.sh, menu → `/usr/local/sbin`, bot, cron, reboot | Fonctionnel mais fragile (voir §4) |
| `core/ui.sh` | Helpers d'affichage terminal (cadres, centrage, couleurs) | Bon, à conserver |
| `core/license.sh` | Vérifie `runway.json` sur `raw.githubusercontent.com/xppsfreetechkmer/continenttunnel` | **Non conforme** au cahier des charges (pas de signature, pas de format Windows, pas de politique permanent/temporaire, pas de reprise) |
| `core/xray.sh` | Installe Xray MOD v25.10.15.3, nginx, certs, config | Fonctionnel, dépendance externe non épinglée |
| `core/sshws.sh` | SSH/Dropbear/WS, PAM, rc.local | Fonctionnel, mot de passe PAM chiffré avec mot de passe en dur `scvps07gg` |
| `core/vpn.sh` | OpenVPN + Squid + OHP | **Partiellement cassé** : `module/vpn.zip` et `module/ohp` absents du package → OpenVPN/OHP ignorés avec WARN |
| `core/setup_zivpn.sh`, `setup_dns.sh`, `setup_udp.sh`, `hysteria2.sh`, `tuic.sh`, `wireguard.sh` | Protocoles UDP/DNS | WireGuard exclu du flux auto (installeur communautaire externe, réactive IPv6) — à réimplémenter proprement |
| `core/webpanel.sh` | Build Node 20 + React, déploie `/opt/ct-webpanel`, port 8443/9091-9094 | Fonctionnel, mais SQLite + Node (voir §5) |
| `menu/menu.sh` | Menu principal terminal | Fonctionnel, check update **désactivé** (ancien repo supprimé → 404 écrasait `update`) |
| `menu/vless|vmess|trojan|socks|ssh|...` | CRUD comptes via `sed` sur `/etc/xray/config.json` avec marqueurs `### user expiry uuid` | **Architecture fragile** : édition textuelle du JSON, pas de DB, pas de transactions |
| `menu/ppsbot.py` + `module/*_core.py` | Bot Telegram (pyTelegramBotAPI) | Fonctionnel mais **logique dupliquée** avec le panel et les scripts Bash (3 implémentations des mêmes règles) |
| `module/webpanel/server` | Express + better-sqlite3, JWT, expiry scheduler | Le plus structuré, mais SQLite, pas de RBAC complet, pas de quotas trafic réels |
| `module/webpanel/frontend` | React + shadcn/ui, pages Admin/Reseller | Bon design de base, pas de i18n EN/FR, pas de thème clair/sombre complet, pas de SPA restore |
| `module/config.json` / `nginx.conf` | Xray + reverse proxy WS/gRPC sur 443/80 | Cohérent, mais ports documentés contradictoires (README vs `port_info`) |

## 3. Interactions entre composants

```
pps.sh ──► core/*.sh ──► /etc/xray/config.json + nginx.conf + systemd
   ├──► menu/*.sh ──► sed direct sur config.json ──► systemctl restart xray
   ├──► ppsbot.py ──► module/*_core.py ──► même sed + systemctl
   └──► webpanel (Node) ──► SQLite (/etc/ct/webpanel-data/ct.db)
                              └──► scripts.ts (suspend SSH) ──► useradd/usermod
```

**Problème central :** 3 interfaces (Bash, Bot Python, Panel Node) écrivent dans **3 stockages différents** (fichier JSON Xray, fichiers JSON du bot, SQLite) sans source de vérité unique. Conséquence : incohérences d'expiration, de quotas, de permissions.

## 4. Erreurs, répétitions, conflits identifiés

1. **Licence non sécurisée** : `runway.json` lu en clair, sans signature, sans empreinte, sans format `XXXXX-...`, sans distinction permanent/temporaire, sans reprise d'installation, sans période de grâce. URL en dur `xppsfreetechkmer` ≠ dépôt actuel `codetechapp`.
2. **Mises à jour cassées** : `menu/update.sh` et le check dans `menu.sh` pointaient vers un repo supprimé → écrasement par page 404. Désactivé en urgence, pas de système de MAJ signé.
3. **Fichiers manquants** : `module/vpn.zip`, `module/ohp`, `core/validator.sh`, `menu/expiry.sh` référencés mais absents → WARN silencieux, fonctionnalités mortes.
4. **Ports contradictoires** : README (VLESS WS 443/80) vs `docs/port_info` (VMESS TLS 80, NTLS 443 — inversé) vs `nginx.conf` (443 TLS, 80 HTTP). Risque de conflit 443 panel/VPN non documenté.
5. **Duplication de logique** : validation username/password/days copiée dans `ppsbot.py`, `menu/*.sh`, `webpanel/server/routes/*` avec des règles différentes (min 4 vs min 6, `@` jamais exigé).
6. **Comptabilisation trafic absente** : `config.json` active `StatsService` mais aucun service ne collecte les compteurs → quotas fictifs. README l'avoue (« Known Bugs »).
7. **Timezone incohérente** : `Asia/Kuala_Lumpur` dans `pps.sh`/`xray.sh` vs `Africa/Douala` exigé pour l'anti-brute-force.
8. **Sécurité** : mot de passe PAM en dur, `sed` avec interpolation shell (injection), `curl | bash` pour Xray, pas de CSRF, JWT sans rotation, erreurs exposées, `hosts.txt` 13 Mo chargé en mémoire.
9. **Installateur non transactionnel** : `main()` enchaîne tout puis `reboot` sans jalons, sans reprise, sans sauvegarde/rollback, `apt remove ufw/firewalld/nginx` destructif.
10. **Redondances** : `sshws.sh` vs `websocket.sh` supprimé, `config.json` vs `xray_config_full.json`, `netguard` vs `blocker.sh`, 2 systèmes de bannière.

## 5. Dépendances

- **Système :** Ubuntu/Debian, nginx, dropbear, stunnel5, squid, openvpn, fail2ban, vnstat, certbot, iptables-persistent, chrony, Node 20 (panel), Python 3 + pyTelegramBotAPI.
- **VPN :** Xray MOD v25.10.15.3 (fork non officiel `dotywrt`), udp-custom, newudpgw, badvpn, dnstt, ZiVPN.
- **Risques :** fork Xray non audité, `curl | bash` sans checksum, Node/npm sans lockfile vérifié, Python sans venv, PostgreSQL absent (SQLite utilisé).

## 6. Failles de sécurité principales

- Licence falsifiable (pas de signature Ed25519/RSA, pas de clé publique intégrée).
- Injection via `sed`/`grep` sur `config.json` (username non échappé).
- Secrets en clair (PAM, `config.json` initial, JWT par défaut `admin123`).
- Pas de rate-limit persistant par IP/compte avec reset `Africa/Douala`.
- Pas d'isolation de branche (un reseller peut deviner l'ID d'un autre).
- Bot et panel sans journalisation unifiée, sans protection CSRF.
- `hosts.txt` et binaires sans vérification d'intégrité.

## 7. Fonctionnement actuel de l'installation

`unzip → ./pps.sh → check_license → show_tns (accept) → add_domain (DNS check) → run_scripts (9 core) → install_menu/bot → cron → reboot`. Aucune reprise si interruption, aucune sauvegarde avant modification système.

## 8. Panel, bot, protocoles — verdict

- **Panel :** base saine (Express + React) mais SQLite, pas de PostgreSQL, pas de hiérarchie stricte (admin peut créer admin ? à vérifier), pas de confidentialité des configs, pas de quotas réels, pas d'i18n.
- **Bot :** complet en fonctionnalités mais logique séparée, pas de partage de règles avec le panel.
- **Protocoles :** VLESS/VMess/Trojan/SOCKS/SS (WS+gRPC), SSH/Dropbear/WS, Hysteria2, TUIC, WireGuard (exclu), ZiVPN, SlowDNS, UDP-Custom, OpenVPN (cassé). Ports 443 partagés via nginx (bonne approche) mais non documentés proprement.

## 9. Fonctionnalités utiles à conserver

- `core/ui.sh` (cadres terminal), `nginx.conf` (reverse proxy), `pps.sh:resolve_ipv4` (cache IP), `webpanel` (structure Express/React, expiry scheduler), `xray_core.py` (génération de liens), `blocker.sh` (blocage torrent/pub), `bbr.sh`.
- Tout le reste doit être **réécrit autour d'un backend unique** (voir `ARCHITECTURE.md`).

## 10. Conclusion de l'audit

Le projet actuel est un **autoscript fonctionnel mais non plateforme** : pas de source de vérité unique, pas de sécurité licence, pas de comptabilisation, pas de hiérarchie stricte. La refonte doit repartir de zéro sur le backend (Python + PostgreSQL) en conservant les moteurs VPN (Xray, SSH, UDP) et l'ergonomie terminal/panel.

→ Voir `docs/ARCHITECTURE.md` pour la cible, puis `prototype-panel/` pour validation visuelle avant backend.
