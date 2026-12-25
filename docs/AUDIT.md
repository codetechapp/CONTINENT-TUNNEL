# CONTINENT TUNNEL — Audit complet (Étape 1)

> **MISE À JOUR 2026-12-25 — statut des problèmes listés dans ce document :**
> ce document est l'audit **historique** du 2026-12-24 (état v1.4.0). Depuis :
> - **#1 Licence** : toujours en clair dans `runway.json` (choix assumé : liste de contrôle côté dépôt, IPs autorisées) — inchangé.
> - **#2 Mises à jour** : `menu/update.sh` supprimé du flux ; pas de MAJ automatique — inchangé (assumé).
> - **#3 Fichiers manquants** : `core/validator.sh` existe désormais (local) ; `module/vpn.zip`, `module/ohp`, `menu/expiry.sh` toujours absents — chemins concernés neutralisés proprement (WARN explicite), pas de fonctionnalité morte silencieuse.
> - **#4 Ports contradictoires** : **CORRIGÉ** — SSH 22/80/443, VMess/VLESS TLS 443 / NTLS 80, UDP Custom 1-65535, table unique `docs/port_info`, 109/8880 supprimés de toutes les surfaces clients.
> - **#5 Duplication de validation** : **CORRIGÉ** côté nouveau backend (`backend/app/validation.py` unique, appliqué partout) ; les doublons v1 (`menu/*.sh`, `ppsbot.py` legacy) restent mais ne sont plus le chemin officiel.
> - **#6 Comptabilisation trafic absente** : **CORRIGÉ** — `tools/traffic_collector.py` (réel, statut honnête « unavailable » si source absente) + `backend/app/services/traffic.py` avec offset et auto-suspension par quota.
> - **#7 Timezone incohérente** : **CORRIGÉ** — `Africa/Douala` partout (`pps.sh`, `core/xray.sh`, backend).
> - **#8 Sécurité** : **PARTIELLEMENT CORRIGÉ** — mot de passe PAM en dur **supprimé** (`core/sshws.sh` ne touche plus à PAM, `module/password` supprimé) ; interpolation `sed` restreinte ; nouveau backend : secrets générés à l'installation (`/etc/ct/backend.env`, 600), jamais dans le dépôt, JWT + Fernet réels, erreurs génériques (pas de trace).
> - **#9 Installateur non transactionnel** : **CORRIGÉ** — `installer/install.sh` transactionnel à 10 jalons avec reprise, sauvegardes, échec = message précis (le v1 `pps.sh` reste legacy).
> - **#10 Redondances** : **ASSUMÉ** — v1 conservé pour compatibilité, chemin officiel = `installer/` + `backend/` + `panel/` + `terminal/`.


## BOUCLE D'AUDIT ITÉRATIVE 2026-12-25 (exigée par le propriétaire)

Audit complet → correction → tests → nouvel audit complet, jusqu'à un cycle sans
aucune erreur. **Bilan : 6 cycles, 24 erreurs trouvées et toutes corrigées.**

- **Cycle 1 — 12 erreurs** : config.json cassé, signatures PPS hors endroits
  autorisés (7 fichiers), traffic_collector absent (créé, réel), fuseau
  Asia/Kuala_Lumpur (→ Africa/Douala), menu super-admin sans retour, settings
  factice (réécrit : persistance réelle + nginx + rollback), bot sans auth
  (→ auth réelle), désinstallation incomplète (réécrite), protocoles surévalués
  (→ statuts honnêtes), secrets « change-me » sans avertissement, images non
  ignorées, CRLF service xray. → **48 pytest + 17 E2E verts.**
- **Cycle 2 — 6 erreurs** : `req=None` sans annotation (500 garanti sur PUT
  settings), conflit DNAT UDP ZiVPN 6000-19999 ↔ UDP Custom 1-65535 (→ACCEPT
  5667 seul), AUDIT.md obsolète, mot de passe PAM en dur `scvps07gg` +
  `module/password` chiffré dans le dépôt (→ supprimés), limitation README
  incomplète sur SOCKS/UDP-Custom/ZiVPN sans moteur, URIs custom TLS fausses
  (`:80` au lieu de `:2083` non-TLS → helpers `_security_for_ports`/`_first_port`
  branchés + tests). → **49 pytest + 17 E2E verts.**
- **Cycle 3 — 3 erreurs** : **CRITIQUE** — jalon 2 : `echo | python3 - <<'PY'`
  (heredoc écrase le pipe → stdin vide → licence TOUJOURS rejetée, installation
  impossible) → données via fichier temp + test de reproduction ; jalon 9 :
  exigeait ≥2 `location /ssh` (faux échec sur config certbot à bloc unique) →
  ≥1 + vérification :443 à l'écoute ; (traductions FR : fausse alerte vérifiée).
  → **49 pytest + 17 E2E verts.**
- **Cycle 4 — 2 erreurs** : **CRITIQUE** — rien ne copiait le dépôt vers
  `/opt/continent-tunnel` (WorkingDirectory du service backend → le service ne
  pouvait JAMAIS démarrer, échec garanti au jalon 7) → copie ajoutée +
  super-admin créé depuis la copie déployée + **simulation réelle du chemin
  complet M7 exécutée (health + login + panel OK)** ; `iproute2` (`ss -ltn`)
  absent de la liste apt. → **49 pytest + 17 E2E verts.**
- **Cycle 5 — 1 erreur** : jalon 4 utilisait `dig` AVANT l'installation de
  `dnsutils` (jalon 5) → vérification DNS toujours fausse sur image minimale
  (reproduit : `dig` absent du système de test) → `getent ahostsv4` + repli dig.
  → **49 pytest + 17 E2E verts.**
- **Cycle 6 — 0 erreur** : relecture intégrale d'install.sh, test réel de
  nginx_wire (map préservée, 2 blocs servis, gRPC corrects), core/*.sh et
  menu/*.sh scannés, routes/secrets/signatures/pipes-heredoc vérifiés, batterie
  complète verte. **Condition d'arrêt atteinte : dernier audit sans erreur.**

## CYCLE 7 — INCIDENT VPS RÉEL 2026-12-25 (retour propriétaire)

Installation réelle sur VPS Ubuntu 22.04 (avec Docker) : échec au jalon 6. **Deux bugs
réels de l'installateur**, absents du sandbox (pas de Docker, /tmp non vierge) :

1. **`tar -C /tmp/ct-sb` sans création du répertoire** → échec silencieux (`set -u` sans `-e`,
   aucun `|| fail`) → jalon 5 marqué fait sans sing-box installé. **Corrigé** :
   `installer/preflight.sh::ct_heal_engine_binaries` (mkdir préalable + échec bruyant +
   vérification des deux binaires) appelé en M5 **et en M5b à chaque lancement** (répare les
   systèmes à moitié installés). Reproduit à l'identique puis prouvé corrigé (Xray 26.12.22 +
   sing-box 1.14.11 extraits depuis /tmp vierge).
2. **Port 80 déjà occupé par un conteneur Docker** → nginx n'a jamais pu démarrer → certbot a
   échoué et l'installateur accusait à tort « DNS / firewall ». **Corrigé** : pré-vol
   `ct_assert_ports_free 80 443` exécuté à chaque lancement tant que HTTPS n'est pas configuré
   — nomme le processus (PID) et le conteneur Docker, donne les commandes exactes ; M6 vérifie
   que nginx est RÉELLEMENT actif avant certbot ; l'échec certbot diagnostique maintenant la
   vraie cause (nginx mort → port occupé, avec la liste ; nginx actif → DNS/firewall).
   Reproduit avec un faux occupant : détection + message vérifiés.

Leçon systémique appliquée : toute commande critique de l'installateur a désormais `|| fail`
(apt, nginx start/reload, extractions) — plus aucun échec silencieux possible sur le chemin
d'installation. **5 tests de régression permanents ajoutés** (`backend/tests/test_installer_regressions.py`)
qui exécutent les vraies fonctions de `preflight.sh`. Batterie : **54 pytest + 17 E2E verts**.

## CYCLE 8 — RÉINSTALLATION DE ZÉRO BLINDÉE (2026-12-25)

Le propriétaire réinstalle de zéro sur le VPS réel (Ubuntu 22.04 + Docker + **ufw**).
Relecture ciblée de TOUT ce qui peut casser dans ce scénario — **4 erreurs de plus
trouvées et corrigées avant qu'elles ne se produisent** :

1. **Pare-feu jamais ouvert** : le VPS a ufw (visible dans le log apt) ; l'installateur
   n'ouvrait jamais 80/443 → le défi HTTP-01 de Let's Encrypt aurait échoué MÊME avec le
   port 80 libre et nginx démarré → « erreur fatale » suivante garantie. Corrigé :
   `ct_open_firewall_for_panel` (22 d'abord — jamais de lockout — puis 80/443) appelé
   avant certbot ; inactif si ufw absent/inactif. Testé avec un stub ufw (actif → règles
   posées ; inactif → rien touché).
2. **Rate-limit Let's Encrypt non diagnostiqué** : après les échecs du propriétaire, LE
   peut répondre « too many failed attempts » (5 échecs/h/domaine) → l'ancien diagnostic
   aurait encore accusé DNS/firewall. Corrigé : branche dédiée, message « attends 1 h,
   relance, ne boucle pas ».
3. **Mot de passe PostgreSQL orphelin** : après une tentative partielle, le rôle
   `continent` existe avec un ancien mot de passe aléatoire ; le fichier étant effacé,
   un nouveau mot de passe était généré sans jamais être appliqué au rôle → échec garanti
   du login backend au jalon 7. Corrigé : M7 fait désormais `ALTER ROLE ... PASSWORD`
   si le rôle existe (auto-réparation), et `--reset` supprime base+rôle pour un vrai zéro.
4. **Aucune procédure « from zero »** : supprimer le dossier ne suffisait pas (état
   `/etc/ct` persistant → jalons sautés). Ajouté : `./installer/install.sh --reset`
   (confirmation RESET exigée) qui purge état, services, site nginx, /opt, base, puis
   réinstalle M1→M9 complet — paquets apt et services étrangers jamais touchés.

3 tests de régression ajoutés (stub ufw actif/inactif, gardes structurelles reset/ALTER
ROLE/rate-limit) — **8 tests installer au total**. Batterie complète : **57 pytest +
17 E2E verts**.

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

→ Voir `docs/ARCHITECTURE.md` pour la cible, puis `panel/` pour l'interface réelle.
