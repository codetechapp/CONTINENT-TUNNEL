# CONTINENT TUNNEL

**VPN provisioning suite — 🜲 PPS_TECH 🜲**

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

Puis reboot → `menu` (terminal) et `https://ton-domaine/` (panel).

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

## Structure du dépôt

```
pps.sh              — installateur v1 (legacy, conserve les protocoles existants)
installer/          — install.sh (transactionnel, HTTPS, moteurs câblés, jalons repris) + uninstall.sh + nginx_wire.py
backend/            — FastAPI + PostgreSQL (API unique panel/terminal/bot) + moteur SSH réel (services/engines.py)
panel/              — SPA web réelle (toutes les actions appelées le serveur)
terminal/menu.sh    — console anglaise (ASCII « CONTINENT TUNNEL », sans TTY)
bot/ppsbot.py       — Telegram (mêmes API/permissions, aucun contournement)
core/ menu/ module/ — moteurs et menus protocoles (v1)
tools/              — fetch-bundles.sh (binaires), traffic_collector
docs/               — AUDIT, ARCHITECTURE, PROTOCOLS, COMPATIBILITY, BINARIES, OBFUSCATION, port_info
```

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
