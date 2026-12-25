# CONTINENT TUNNEL

**VPN provisioning suite — 🜲 PPS TECH 🜲**

Protocoles : VLESS, VMess, Trojan, SOCKS, Shadowsocks, SSH/Dropbear/WS, Hysteria, Hysteria2, TUIC, WireGuard, AnyTLS, ShadowTLS, Naive, Mieru, OpenVPN, UDP-Custom, SlowDNS, ZiVPN, Squid, OHP.

---

## Installation — une seule commande

Sur le VPS (Ubuntu 18.04+ / Debian 10+, root) :

```bash
apt update && apt install -y git && git clone https://github.com/codetechapp/CONTINENT-TUNNEL.git && cd CONTINENT-TUNNEL && chmod +x installer/install.sh && ./installer/install.sh
```

> Les binaires de protocoles sont **déjà dans le dépôt** (`module/bin/`, ~45 Mo, Xray v26.12.22 + sing-box v1.14.11 avec SHA256) : le clone les apporte, l'installateur ne télécharge **rien** pour les protocoles et vérifie les SHA256.

L'installateur demande **tout** à l'écran (aucun fichier à modifier avant) :
1. **Clé de licence** (validée en ligne, AVANT domaine et services)
2. **Domaine** du panel (vérifie le pointage DNS, 5 essais)
3. Certificat **HTTPS automatique** (certbot + renouvellement auto) — échec = message précis, rien de faux n'est déclaré
4. **Identifiants super-admin** (nom avec `@` + mot de passe ≥ 6 caractères, validés à la saisie)
5. Mot de passe PostgreSQL **généré automatiquement** (jamais dans le dépôt)

Puis il **câble réellement les moteurs** (jalon 6b) : Dropbear interne 8888, bridge ws-dropbear `127.0.0.1:8880`, service Xray (binaire local + config JSON valide), et nginx reçoit les emplacements `/ssh`, `/vless`, `/vmess`, `/trws`, `/ssws` (+ gRPC) sur 80 **et** 443 — vérifiés à la fin (service actif, ports à l'écoute, `/ssh` présent sur les deux ports, **login super-admin testé contre PostgreSQL**). Un échec quelque part = message précis + reprise au même jalon en relançant.

Puis :
6. **VLESS Reality sur 443** (chantier validé) — Xray prend le 443 avec fallback vers nginx interne `127.0.0.1:8443` : le panel HTTPS, le SSH WSS et les chemins ws/grpc restent servis sur le même 443. Chaque étape est vérifiée par le vrai moteur, tout échec = restauration automatique des deux configs.
7. **Console terminal** — commandes `menu` et `continent` installées ; **root ouvre le menu automatiquement à la connexion** (secret local 0600 sur 127.0.0.1, protections Linux intactes).
8. **Bot Telegram** — service `ct-bot` installé, configurables depuis le panel ou le terminal (token chiffré, admins mappés à des comptes panel).
9. **Reboot obligatoire préparé** — programmé à +1 minute en fin d'installation (`--no-reboot` pour reporter), puis **vérifié** à la première connexion root (état réel des services).

Puis → `menu` (terminal, catégories A-E) et `https://ton-domaine/` (panel bleu océan).

---

## Ports des protocoles (référence — détail complet : `docs/port_info`)

| Protocole | Port(s) |
|---|---|
| SSH Direct (OpenSSH/Dropbear) | **22** |
| SSH Payload (HTTP injector) | **80** |
| SSH WebSocket + TLS (WSS) | **443** |
| VMESS / VLESS / TROJAN / SOCKS — TLS | **443** |
| VMESS / VLESS / TROJAN / SOCKS — NTLS | **80** |
| VMESS custom TLS / NTLS | 2083 / 2082 |
| VLESS custom TLS / NTLS | 2087 / 2086 |
| Hysteria2 / TUIC | UDP **443** |
| WireGuard | UDP 51820 |
| UDP Custom | **1-65535** (plage complète, configurable) |
| ZiVPN | UDP 5667 |
| SlowDNS (dnstt) | UDP 53 (tous ports) |
| OpenVPN TCP / UDP | 1194 / 2200 |
| Squid | 3128, 8080 |
| OHP | 8000 |
| Panel web | **443** via domaine + certbot (reverse proxy → 127.0.0.1:8000) |

Les anciens ports exotiques (109, 8880 publics…) ne sont **plus jamais annoncés aux clients** : Dropbear 8888 et le bridge WS `127.0.0.1:8880` sont internes uniquement. L'API renvoie pour SSH les identifiants **et** les ports de chaque variante directement (`port_direct` 22, `port_payload` 80, `port_ws_tls` 443, `ws_path` `/ssh`).

---

## ⚠️ AVANT DE LANCER — à préparer (2 choses uniquement)

### 1. Clé de licence + IP du VPS autorisée (sur GitHub)

Fichier **`module/runway.json`** de ce dépôt, branche `main` → ✏️ Modifier → Commit :

```json
[
  { "key": "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX", "ips": ["IP_PUBLIQUE_DU_VPS"], "expires": "2026-12-31", "note": "client A" }
]
```

> L'exemple actuel (`0.0.0.0`) refuse tout le monde : **remplace par tes vraies valeurs**.

### 2. Binaires de protocoles — DÉJÀ FAITS, voici la procédure réelle (pour ne jamais la perdre)

Les bundles sont **déjà commités sur `main`** (le VPS n'a rien à faire). Pour les re-télécharger ou les mettre à jour, la procédure **réellement exécutée et testée le 2026-12-25** sur Windows :

```cmd
cd C:\Users\ppstech
git clone -c core.autocrlf=false https://github.com/codetechapp/CONTINENT-TUNNEL.git
cd CONTINENT-TUNNEL
git config --global user.name "TON_NOM"
git config --global user.email "TON_EMAIL_ou_noreply"
"C:\Program Files\Git\bin\bash.exe" tools/fetch-bundles.sh
git add module/bin
git commit -m "bundles"
git push origin main
```

Les pièges réels (documentés pour ne pas les re-subir) :
- **Ne jamais taper `bash` dans CMD** : cela lance WSL sans distribution → « Sous-système Windows pour Linux n'a aucune distribution ». Utiliser **Git Bash** (`"C:\Program Files\Git\bin\bash.exe"` ou clic droit → « Open Git Bash here »).
- **`core.autocrlf=false`** au clone, sinon les fins de ligne Windows cassent les scripts bash.
- **Les commandes git se lancent dans le dossier du dépôt cloné**, jamais dans `C:\Users\ppstech` (« not a git repository » sinon).
- **`git config user.name/user.email` avant le premier commit** (« Author identity unknown » sinon).
- Dépôt déjà cloné → faire d'abord **`git pull origin main`**.
- Le push se fait sur **`main`**.

Linux/macOS : `bash tools/fetch-bundles.sh && git add module/bin && git commit -m "bundles" && git push origin main`.

Le script (v2) résout les versions **sans l'API GitHub** (plus de 404 par rate-limit), retente avec des versions épinglées en cas d'échec, et affiche des URLs de secours navigateur. Détail complet : **`docs/BINARIES.md`**.

---

## Les trois interfaces — une seule base, une seule API

**Panel web** (identité visuelle bleu océan, charte exacte du propriétaire : `#06182B` `#071F36` `#0B2540` `#102F4D` `#174466` `#087FC1` `#16B9F2` `#35C9E8` `#EDF6FF` `#9DB5CC`) — sidebar CONTINENT TUNNEL + 🜲 PPS TECH 🜲, déconnexion fixée en bas, sections Dashboard (liste des clients, filtres créateur/rôle, sélection multiple + actions groupées confirmées, état vide avec bouton créer), fiche client, Admins, Revendeurs, Sous-revendeurs, Protocoles autorisés, Nœuds, Quotas, Stats, Bot Telegram, Paramètres, Sécurité, Domaine & HTTPS. **L'URL reste le domaine HTTPS seul** — navigation interne, aucun `#`, aucun identifiant. Anglais par défaut, français sélectionnable et mémorisé.

**Terminal** (`menu` / `continent`) — cadres `╭─╮` « extrémités en point » de l'installateur d'origine, titres centrés, catégories : **A** Protocoles (21, état moteur réellement sondé) · **B** Système · **C** Admins/Revendeurs · **D** Configuration (domaine, bot, nœuds) · **E** Maintenance/Sécurité (audit, sauvegarde, désinstallation). Connexion root sans mot de passe via secret local (décision validée), CTRL+C pour sortir.

**Bot Telegram** — /start /status /clients /users /stats /protocols /create (guidé, champs validés par protocole) /suspend /resume /delete (confirmé) /renew /quota. Chaque admin Telegram est **mappé à un compte panel** : mêmes permissions, mêmes quotas, mêmes refus de doublons — tout est appliqué par le backend central.

## Règles serveur (jamais contournées par une interface)

- **Quotas** : débit immédiat à la création ; l'enfant débite le parent ; à la suppression, **seul le non-consommé est restitué** ; client expiré = rien n'est restitué ; consommation = trafic réellement mesuré, jamais simulé (limites par protocole : `docs/LIMITATIONS.md`).
- **Autorisations de protocoles** : le super-admin fixe la liste par utilisateur ; appliquée côté serveur partout.
- **Nœuds** : le super-admin gère, admins/revendeurs ne créent que sur leurs nœuds autorisés, protocole disponible vérifié ; provisioning sur nœud externe honnêtement refusé dans cette version (documenté).
- **Doublons** : refus centralisé (panel + moteur) pour les trois interfaces.
- **Déconnexion réelle** : la session est révoquée en base (token mort immédiatement) ; anti-bruteforce progressif, audit complet, mots de passe panel hachés bcrypt, identifiants VPN chiffrés.

## Structure du dépôt

```
installer/          — install.sh (transactionnel, HTTPS, Reality 443, terminal, reboot obligatoire) + uninstall.sh (super-admin, ne supprime que CT) + xray_reality_setup.py
backend/            — FastAPI + PostgreSQL : API unique panel/terminal/bot, moteurs réels (SSH, ZiVPN, Xray JSON), quotas, nœuds, autorisations, bot gateway
panel/              — SPA bleu océan réelle (URL sans #, toutes les actions appelées le serveur)
terminal/           — menu.sh (catégories A-E, cadres ╭─╮ « extrémités en point ») + ct_ui.sh
bot/ppsbot.py       — Telegram complet (gateway backend, aucune logique propre)
core/ menu/ module/ — moteurs et menus protocoles du script initial (préservés)
tools/              — fetch-bundles.sh (binaires), traffic_collector
docs/               — AUDIT, ARCHITECTURE, PROTOCOLS, LIMITATIONS, COMPATIBILITY, BINARIES, OBFUSCATION, port_info
```

## Désinstallation (super-admin uniquement)

Depuis le terminal : catégorie **E → UNINSTALL** (confirmation tapée « DELETE CONTINENT ») ou `./installer/uninstall.sh`. Sauvegarde la base d'abord, ne supprime **que** les ressources CONTINENT TUNNEL, propose (option) le retrait des moteurs installés par CT, ne touche jamais au reste du VPS.

## Configuration & maintenance

| Action | Commande |
|---|---|
| Ouvrir le terminal | `menu` |
| Panel | `https://ton-domaine/` |
| Statut services | `systemctl status continent-backend nginx dropbear ws-dropbear xray certbot` |
| Renouvellement TLS | automatique (`certbot timer`) — test : `certbot renew --dry-run` |
| Journal d'audit | panel → ou `GET /api/audit/` (super-admin) |
| Comptabilisation trafic | `tools/traffic_collector.py` (parses Xray access log → BDD) |
| Sauvegarde BDD | `pg_dump -U continent continent > backup.sql` |
| Désinstallation | `installer/uninstall.sh` (confirmation "UNINSTALL" + backup) |

## Tests réels exécutés (2026-12-25)

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && ../.venv/bin/python -m pytest tests/ -q
```

**Résultat : 57 passed** (Python 3.11) :
- cycle de vie client complet (create → list → suspend → resume → renew → quota → credentials → delete)
- **moteur SSH réel** : un client SSH déclenche `useradd` + `chpasswd` (username système valide, sans `@`), suspend = `usermod -L`, resume = `-U`, renew = `-e`, delete = `userdel` — prouvé par tests statefuls ; un échec moteur est **rapporté** (`engine_warning`), jamais maquillé en succès
- **specs de ports verrouillées** : SSH renvoie username/password + port_direct 22 / port_payload 80 / port_ws_tls 443 ; UDP-Custom `1-65535` ; VMess/VLESS TLS 443 / NTLS 80 ; aucun 109/8880 dans les surfaces clients ; nginx `/ssh` sur 80 et 443
- entrées invalides refusées (pas de `@`, jours négatifs, 31 j pour non-super, quota géant)
- quotas distribués réels (attribué 50 GB → distribué 20 GB → restant 30 GB)
- règles de rôles (admin ne crée pas admin ; revendeur ne crée pas sous-revendeur ; permission jamais automatique)
- changement de rôle conserve les clients ; isolation de branche
- **variables d'environnement honorées** (`CT_DATABASE_URL`, `CT_JWT_SECRET`, `CT_PANEL_DOMAIN` → les URI portent le vrai domaine)
- journal d'audit ; confidentialité configs ; bannière SSH réelle

**E2E (serveur live + curl) : 17 passed / 0 failed** — relançable :

```bash
cd backend && rm -f e2e_fresh.db && ../.venv/bin/python tests/seed_e2e.py
CT_DATABASE_URL="sqlite:///$PWD/e2e_fresh.db" ../.venv/bin/python -m uvicorn app.main:app --port 8770 &
bash tests/e2e_smoke.sh 8770
```

**Sous-composants de l'installateur testés séparément :**
- `installer/nginx_wire.py` : testé contre les **deux styles de config que certbot produit** (bloc séparé / bloc unique) — câble `/ssh` + tous les chemins sur chaque bloc servant le domaine, ne touche jamais le bloc `return 301`, idempotent, accolades équilibrées, garde domaine inconnu ;
- flux M7 simulé de bout en bout : `backend.env` sourcé → serveur démarré → login OK → URI SSH réelle `ssh://user:pass@vpn.example.com:443#CT` ;
- heredoc nginx de M6 : rendu vérifié (`$http_upgrade` préservé, domaine substitué).

## Dépannage — erreurs réelles rencontrées et corrigées

**`[CT[ERROR] Port 80 is ALREADY USED by another process`** (rencontré sur VPS réel avec Docker) :
un autre service (souvent un **conteneur Docker**) écoute déjà sur le port 80 — nginx ne peut pas
démarrer et le certificat HTTPS est impossible. L'installateur détecte et nomme maintenant le
coupable **avant** de toucher à quoi que ce soit. Sur le VPS :

```bash
ss -ltnp 'sport = :80'                      # quel processus tient le port 80 ?
docker ps --format '{{.Names}} -> {{.Ports}}' 2>/dev/null | grep :80   # quel conteneur ?
```

Arrête ce service/conteneur (`docker stop NOM` ou `systemctl disable --now SERVICE`), puis
relance `./installer/install.sh` — **il reprend exactement là où il s'était arrêté**
(état dans `/etc/ct/install.state`).

**`tar: /tmp/ct-sb: Cannot open: No such file or directory`** (rencontré sur VPS réel) :
l'extraction de sing-box échouait silencieusement sur machine fraîche et le jalon 5 était
quand même marqué fait. Corrigé : l'installateur crée les répertoires, échoue bruyamment en
cas de souci, et **répare automatiquement** les binaires xray/sing-box manquants à chaque
lancement (bloc M5b) — une ré-exécution après `git pull` suffit.

**Reprise après échec** : l'installateur est transactionnel — corrige la cause affichée en clair,
puis `./installer/install.sh` reprend au jalon échoué sans rien refaire depuis le début.

**Réinstaller VRAIMENT de zéro** (après une tentative ratée) :

```bash
cd /root && rm -rf CONTINENT-TUNNEL
git clone https://github.com/codetechapp/CONTINENT-TUNNEL.git && cd CONTINENT-TUNNEL
ss -ltnp 'sport = :80'                                  # qui occupe le port 80 ?
docker ps --format '{{.Names}} -> {{.Ports}}' | grep :80  # conteneur Docker ?
docker stop NOM_DU_CONTENEUR                             # libérer 80 (et 443)
chmod +x installer/install.sh && ./installer/install.sh --reset
```

`--reset` efface toute trace d'une tentative précédente (état `/etc/ct`, nos services,
notre site nginx, notre base PostgreSQL `continent`) puis fait une installation complète
M1→M9. Les paquets apt et les services étrangers (Docker…) ne sont jamais touchés ;
il faut taper `RESET` pour confirmer.

**Pare-feu** : si `ufw` est actif, l'installateur ouvre lui-même 22/80/443/tcp (incident
réel : ufw actif → le défi Let's Encrypt échouait même avec nginx démarré).

**« too many failed attempts » (Let's Encrypt)** : après plusieurs échecs, Let's Encrypt
bloque temporairement le domaine (1 h). L'installateur l'affiche clairement : attends 1 h
puis relance `./installer/install.sh` — il reprend au jalon du certificat. Ne boucle pas.

## Limitations connues

1. **Installation complète sur VPS** : nginx, certbot, dropbear, systemd ne peuvent pas tourner dans le sandbox de dev — le chemin d'installation est vérifié par syntaxe (`bash -n`), tests unitaires et **simulations réelles des composants** (voir ci-dessus) ; la preuve finale = une installation sur VPS avec domaine pointé. L'installateur **échoue avec un message précis** au lieu de prétendre réussir si un composant ne démarre pas.
2. **Connexions VPN réelles** (v2rayNG, OpenVPN Connect, HTTP Custom…) : nécessitent un VPS public + domaine — non exécutables dans le sandbox. Les configs générées sont structurellement valides ; validation finale côté client à faire sur VPS.
3. **Comptabilisation trafic** : réelle via Xray access log (jamais inventée) ; SSH = bannière `issue`/profile.d ; protocoles sans bannière serveur = limitation documentée, pas simulée.
4. **Ubuntu 18.04 / Debian 10** : bootstrap Python 3.12 via `uv` en place, non exécuté sur ces OS ici (voir `docs/COMPATIBILITY.md`). sing-box sur glibc 2.27 peut échouer — l'installateur vérifie et signale au lieu de prétendre réussir.
5. **webpanel v1** (`module/webpanel`) : conservé pour compatibilité ; le panel officiel est `panel/` (nouveau).
6. **Provisioning par protocole (honnête, complet)** : **SSH = provisioning système complet** (`useradd`/`chpasswd`/`usermod`/`userdel`, prouvé par tests). **VLESS/VMess/Trojan/Shadowsocks** : moteur Xray câblé et routé (inbounds 127.0.0.1 + nginx), mais l'ajout dynamique des comptes clients dans la config Xray n'est pas encore automatisé. **SOCKS / UDP-Custom / ZiVPN** : identifiants générés et stockés (chiffrés), **aucun provisioning moteur automatique** pour l'instant — non déclaré fonctionnel.

## Documentation

`docs/BINARIES.md` · `docs/AUDIT.md` · `docs/ARCHITECTURE.md` · `docs/PROTOCOLS.md` · `docs/COMPATIBILITY.md` · `docs/OBFUSCATION.md` · `docs/port_info`

---

🜲 PPS_TECH 🜲 — CONTINENT TUNNEL

---

## Overhaul 2026-12-26 (branch mission) — summary

### Telegram bot — fully button-driven
- Inline-button navigation everywhere: dynamic main menu built from the REAL
  permissions returned by the backend, protocol sub-menus, paginated client
  lists with refresh, back/cancel/confirm/home buttons, confirmations before
  sensitive operations, navigation sessions that expire after 10 minutes.
- Unauthorized users get a clear message and a **request-access** button: they
  write a message, every super admin is notified with the sender's Telegram id
  and Accept/Refuse buttons; on acceptance the user is mapped to a panel
  account and can use the bot again.
- Step-by-step client creation (configuration → username → password →
  connection type → duration 7-30 days → quota → recap → confirm) and account
  creation with the SAME backend routes as the panel.
- Sober identity: no vendor signature and no crown symbol in the bot.

### Configurations & PATHs (§1, §4, §5)
- ONE free-form, optionally empty PATH per VMess/VLESS configuration, stored
  with the configuration and used automatically when clients are created;
  editable later (super admin) with a coherent, non-destructive result.
- Custom PATHs now get a REAL external endpoint: a new Xray inbound on a free
  loopback port + an nginx location proxying to it (backup, validation,
  rollback). Previously nginx only proxied the fixed default paths, so custom
  PATH links did not work from external VPN apps.
- Configuration attribution is enforced server-side on client creation, and
  resellers can delegate ONLY the resources they themselves hold
  (`PUT /api/users/{id}/resources`, `config_ids`/`node_ids` at user creation).

### Quotas & durations (§2.5, §6)
- Fixed the "Illimité" display bug: `/api/quotas/me` now returns the
  `allocated_bytes`/`used_bytes`/`remaining_bytes` keys the panel reads (plus
  legacy aliases). 0 GB is limited-to-zero, never silently unlimited; only the
  super admin can create an unlimited account, and non-super-admin creators
  must set an explicit quota.
- Creation duration is **7-30 days for every role and every interface**;
  renewal is **max 30 days per operation** — no Telegram/panel bypass.

### Terminal v1.0.2 (§9, §10)
- Single version source (`terminal/ct_ui.sh`: `CT_VERSION="1.0.2"`), shown in
  the banner, login, exit and `menu.sh --version`.
- Choice normalization: `01`/`1`, `a`/`A`, surrounding spaces; empty or invalid
  entries produce a clear message and re-ask instead of closing the menu.
- Frames adapt to the real terminal width (clamped), Unicode wide characters
  are measured properly (cached, stdlib-only) with an ASCII/no-color fallback.
- New `terminal/update.sh`: `version`, `check` (published vs installed) and
  `apply` (timestamped backup → git pull → sync → service restart → health
  check, with rollback instructions). User data, secrets and configurations
  are never touched. Reachable from menu E → option 5.

### Panel visuals (§8)
- Same ocean-blue identity, slightly more present: lifted background, subtle
  blurred wave shapes, coherent rounded corners, modal backdrop with darkening
  + soft blur, custom select chevrons and thin ocean scrollbars (no system
  look). Configurations can be edited from the panel.

### Tests
- `backend/tests/test_mission_2026.py`: 16 new tests (quota keys, no silent
  unlimited, uniform durations, PATH rules + REAL endpoint provisioning on
  temp Xray/nginx files, attribution & delegation, full Telegram access-request
  flow, bot/terminal/panel static guards).
- Full battery: **122 passed**. E2E smoke: **18/18**.
- Not executed here (needs the VPS/external network): live connections from
  external VPN apps and the live Telegram round-trip — see
  `docs/LIMITATIONS.md`.
