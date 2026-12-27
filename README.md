# 🜲 CONTINENT TUNNEL — 🜲 PPS TECH 🜲

**Auto Script By Continent Team**

Script d'installation et de gestion de tunnels/VPN pour VPS Debian/Ubuntu.
Le panel web, le bot Telegram et le terminal partagent **le meme backend**
(base SQLite unique `/etc/continent/continent.db`), les memes donnees et les
memes controles de droits.

> Le projet est fourni tel quel, sans garantie. Utilisation legale uniquement.

## Installation (commande unique)

Sur un VPS Debian/Ubuntu frais, en root :

```bash
wget -O /root/continent.sh https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/continent.sh && chmod +x /root/continent.sh && /root/continent.sh
```

Ordre de l'installation (21 etapes) :

1. Initialisation et conditions
2. Verification des prerequis (OS, outils, Python sqlite3, depot GitHub, IP)
3. **Validation de la licence** (cle `XXXXX-XXXXX-XXXXX-XXXXX-XXXXX`, ecran en anglais)
4. Verification de l'IP autorisee
5. Verification de l'expiration
6. Demande du domaine (uniquement apres licence valide)
7. Verification DNS
8. Configuration reseau (repo.conf, hosts, fuseau, BBR)
9. Dependances (sans `apt upgrade`, sans redemarrage)
10. Moteurs (Xray, nginx, Dropbear, Stunnel5, WebSocket, OpenVPN, Squid, OHP, ZIVPN, SlowDNS, UDP Custom)
11. Backend, terminal, panel, bot et unites systemd
12. Base de donnees (SQLite, configurations Xray par defaut, domaine synchronise)
13. Configuration SSL (certificat Let's Encrypt via acme.sh)
14. Configuration des protocoles (configuration Xray + routes nginx generees)
15. Configuration des ports
16. Pare-feu (regles du projet, idempotentes)
17. Panel web (service `continentpanel`, controle sante)
18. Bot Telegram (unite installee, configuree plus tard via `continent_bot_panel`)
19. Services et taches planifiees (timers systemd, cron, menu SSH automatique)
20. Verification finale (bloquante : nginx, Xray, panel, HTTPS local, certificat, licence, domaine)
21. Affichage des informations du panel

L'installation s'arrete si une etape critique echoue (licence, moteurs, base,
SSL, Xray, panel, controles finaux). Elle ne modifie pas `PATH`, `HOME`,
`SHELL`, `LANG`, `TERM`, `USER` et ne supprime pas vos fichiers personnels de
`/root`.

### Identifiants du panel

- Fichier `/opt/continent_panel/credentials.txt` (`chmod 600`, root uniquement).
- Depuis le terminal : `Management > Panel web` affiche l'adresse, le compte,
  le fichier, et permet reinitialiser le mot de passe proprietaire (affiche une
  seule fois, jamais dans les journaux) ou ouvrir le panel.
- Les identifiants ne sont jamais exposes aux revendeurs, sous-revendeurs,
  clients ni au bot.

### Menu SSH automatique

A l'ouverture d'une session SSH interactive, l'ecran est nettoye puis
`continent` est lance. Le menu ne s'execute jamais pour `ssh hote commande`,
`scp`, `sftp`, cron, scripts ou outils ; CTRL+C rend le shell.

Desactivation par le proprietaire :

```bash
touch /etc/continent/no-auto-menu      # permanent
export CONTINENT_NO_AUTO_MENU=1        # session courante
```

## Licence centralisee signee

- Format : `XXXXX-XXXXX-XXXXX-XXXXX-XXXXX` (majuscules/chiffres, tirets).
- Source centrale publique : `license/licenses.json` + signature
  `license/licenses.json.sig` (Ed25519).
- La cle publique de verification est integree dans `module/license_core.py`.
  La cle privee de signature reste **hors du depot** ; l'outil d'administration
  `license/sign.py` cree, prolonge, suspend, revoque et signe les licences.
- Une licence associe une cle unique, une ou plusieurs IP autorisees et une date
  d'expiration. Plusieurs licences independantes coexistent dans le meme fichier.
- Le VPS verifie cle + IP + date, cache l'etat signe localement
  (`/etc/continent/license.json`, 600, cle dans `license.key`), conserve un
  historique des validations et supporte une panne de GitHub grace au cache
  signe (jamais de desinstallation sur une panne reseau).
- Une prolongation publiee sur la source centrale est prise en compte
  automatiquement (verification horaire/au demarrage et bouton/commande de
  verification).
- A expiration : fonctionnalites protegees suspendues (terminal, panel, bot,
  comptes, mises a jour), message clair, verification de prolongation possible.
- Apres 7 jours d'expiration **confirmee en ligne** (source accessible, aucune
  prolongation) : sauvegarde automatique puis desinstallation limitee aux
  ressources du projet (`uninstall --force`). Les donnees etrangeres et les
  sauvegardes `/var/backups/continent` sont conservees.
- Verification periodique : `continent-license.timer` (systemd, 6 h).
- Tests locaux : `CONTINENT_LICENSE_BASE_URL`, `CONTINENT_PUBLIC_IP`,
  `CONTINENT_LICENSE_OFFLINE=1`, `CONTINENT_LICENSE_TODAY=AAAA-MM-JJ`.

## Terminal

Console Python unique (`/opt/continent/console.py`) :

- Nettoyage reel de l'ecran (`clear`) a chaque transition importante.
- Cadres calcules selon la largeur reelle du terminal, texte long replie sans
  deborder, bordures alignees, repli ASCII (`CONTINENT_ASCII=1`).
- Selections `1` ou `01`, `2` ou `02`, Entree vide, retour `0`, CTRL+C ;
  une saisie invalide est expliquee et le menu revient apres 3 erreurs.
- Menu principal par categories :
  1. **VPN & PROXY PROTOCOLS** : SSH/WebSocket, VLESS, VMess, Trojan,
     Shadowsocks, SOCKS, HTTP Proxy, WireGuard, Hysteria 2, MASQUE, ZIVPN,
     UDP Custom, Tunnel.
  2. **TOOLS & CONFIGURATION** : configurations, ports, pare-feu, PATH,
     domaine, certificats TLS, noeuds, services, journaux, utilisateurs/roles,
     quotas, sauvegardes, restauration, mises a jour, rollback.
  3. **MANAGEMENT** : panel web, bot Telegram, gestion des comptes, gestion des
     revendeurs, statistiques, informations systeme, securite, installation,
     desinstallation, licence.
- Chaque protocole : creer, lister, rechercher, detail (liens), renouveler,
  suspendre, reactiver, supprimer, quota trafic, mot de passe (SSH/UDP/ZIVPN).
- Toutes les actions passent par le backend commun ; aucun faux succes.

## Panel web

SPA bleu ocean clair (degrade, bulles/gouttes d'eau animees, cartes en verre,
coins arrondis, notifications, modales, responsive, **sans Canvas**), servie
par `continentpanel.py` derriere nginx en HTTPS.

- Connexion, deconnexion, tableau de bord, comptes (creation, detail, lien,
  renouvellement, suspension, reactivation, quota, mot de passe, suppression).
- Configurations Xray (creation, modification, PATH, activation, suppression),
  ports et pare-feu, domaine et certificats TLS (verification, emission /
  renouvellement Let's Encrypt, renouvellement acme).
- Utilisateurs, roles et quotas (proprietaire), revendeurs et sous-revendeurs,
  messagerie Telegram (utilisateurs, demandes, conversations), journal,
  sauvegardes/restauration (proprietaire), services et journaux.
- Page **Licence & systeme** (proprietaire) : statut, verification immediate,
  versions installee/disponible/minimale/obligatoire, application de mise a
  jour, etat des services.
- Page de blocage licence si la licence est invalide (verification et
  deconnexion restent possibles).
- Toutes les actions passent par `POST /api/<action>` (en-tete
  `X-Requested-With: continentpanel`, JSON, cookie `HttpOnly; Secure;
  SameSite=Strict`). Droits verifies cote serveur ; protection PBKDF2-SHA256,
  verrouillage apres 5 echecs/5 min, CSRF, echappement `textContent`, audit.

## Bot Telegram

Bot d'administration synchronise avec le panel et le terminal, protege par le
meme garde-fou licence (message clair si licence invalide).

- Utilisateurs Telegram persistants, une seule notification au super admin,
  demandes d'acces, messagerie (conversations, historique, cloture, echecs
  d'envoi enregistres).
- Memes controles de droits/quotas que le backend ; `/setbrand` reserve au
  super admin.
- Installation : `continent_bot_panel` (menu > Bot Telegram) demande
  l'identifiant Telegram et le token (stocke en 600 dans
  `/etc/continent_bot/config.json`, jamais journalise) puis active
  `continentbot.service`.

## Protocoles Xray

Protocoles : VLESS, VMess, Trojan, Shadowsocks, SOCKS, HTTP, WireGuard,
Hysteria 2, MASQUE, Tunnel (configuration seulement, sans comptes).
TUN n'est pas implemente (absent de cette version de Xray).

Transports : RAW, XHTTP, XDrive, mKCP, gRPC, WebSocket, HTTPUpgrade,
Hysteria, MASQUE.
Securites : none, TLS, REALITY (combinaisons validees selon la documentation
officielle Xray, matrice dans `store.XRAY_MATRIX`).

- Configuration Xray generee depuis la base dans `/etc/xray/config.json`
  (testee par `xray run -test`).
- Routes nginx generees dans `/etc/nginx/conf.d/continent_routes.conf`.
- PATH modifiable depuis le terminal et le panel (validation, comptes
  conserves).

## Ports

- OpenSSH : 22/tcp. Dropbear : 109, 143/tcp. Stunnel5 : 447, 777, 442/tcp.
- nginx : 80/443/tcp (partage par PATH). Backend SSH WS : 127.0.0.1:2080.
- OpenVPN : 1194/tcp, 2200/udp. OHP : 8000/tcp. Squid : 3128, 8080/tcp.
- SlowDNS : 53/udp -> 5300 -> 22. ZIVPN : 5667/udp (redirection 5660-5670).
  UDP Custom : 36712/udp. BadVPN : 7100, 7200, 7300/udp.
- Panel : 127.0.0.1:8787/tcp. Xray API : 127.0.0.1:10085/tcp.

## Comptes, roles et quotas

- Roles : `owner`, `admin`, `reseller`, `sub_reseller`, `client`.
- Droits verifies dans le backend, pas seulement dans les menus : un revendeur
  ne cree pas de revendeur sans autorisation, ne modifie pas son quota, ne voit
  pas les clients d'autres revendeurs ; un admin n'accede pas aux fonctions
  proprietaire (sauvegarde complete, unites systeme, utilisateurs, panel) ; un
  client n'accede pas a l'administration.
- Quotas atomiques (`BEGIN IMMEDIATE`) : pas de quota negatif, pas de double
  creation, pas de depassement concurrent.
- Comptes expires : suspendus dans le moteur et marques `expired` (jamais
  supprimes) ; un renouvellement les reactive.

## Sauvegarde et restauration

- Reservees au proprietaire (`owner`).
- Archive `backup-AAAAMMJJ-HHMMSS.tar.gz` ou `.tar.gz.enc` (AES-256-CBC,
  PBKDF2 via openssl), manifeste avec SHA-256 par fichier.
- Contenu : base (comptes, utilisateurs, quotas, configurations, reglages,
  historique, demandes d'acces, messages) et configuration Xray ; jamais le
  token du bot ni les cles TLS.
- Restauration : verification d'integrite, sauvegarde prealable, adaptation au
  serveur cible (domaine conserve, configurations en conflit desactivees,
  certificats absents signales), retour arriere si echec.

## Mise a jour automatique, rollback, desinstallation

- `update` / `update --auto` / `update --yes` : verrou (`/run/continent-update.lock`),
  lecture de `update.json` (canal `stable` uniquement), comparaison
  version installee / disponible / minimale / obligatoire, licence obligatoire,
  sauvegarde code + base, telechargement de tous les fichiers du manifeste
  `SHA256SUMS` avec verification SHA-256, validation syntaxique, installation,
  migrations (domaine et configs locales preservees), redemarrage cible, controle
  sante (panel, HTTPS local, `nginx -t`, Xray, licence), rollback automatique.
- `continent-auto-update.timer` (systemd, toutes les 30 min, `Persistent=true`)
  lance `python3 /opt/continent/lib/update_core.py auto` sans session SSH.
  `update_core.py` distingue version disponible, installee, minimale et
  obligatoire et empeche deux mises a jour simultanees (`/run/continent-auto-update.lock`).
- `rollback` : restaure le code d'avant la derniere mise a jour ou une
  sauvegarde complete (avec confirmation).
- `uninstall` : supprime uniquement les services, commandes, unites systemd,
  timers, menu automatique et fichiers du projet ; ne supprime pas les paquets
  systeme, ne touche pas a `PATH`, ne supprime jamais `/root/*.sh` ni les
  sauvegardes. `uninstall --force` = mode non interactif (licence expiree).

## Structure du depot

- `continent.sh` : installateur (licence avant domaine).
- `module/` : backend unifie (`store.py`, `continent_core.py`, `xray_core.py`,
  `xray_conf.py`, `configs_core.py`, `ports_core.py`, `ssh_core.py`,
  `zivpn_core.py`, `backup_core.py`, `telegram_api.py`, `continent_cli.py`,
  `cert_core.py`, `license_core.py`, `update_core.py`), services et fichiers
  systeme.
- `menu/` : `continentpanel.py` (panel), `continentbot.py` (bot),
  `console.py` (terminal) et commandes shell (dont `update.sh`,
  `uninstall.sh`, `rollback.sh`, `continent_bot_panel.sh`).
- `core/` : scripts d'installation des moteurs (Xray, SSH WS, VPN, ZIVPN,
  SlowDNS, UDP, validation).
- `systemd/` : unites `continent-auto-update`, `continent-license` et
  `continent-menu.sh` (menu SSH automatique).
- `license/` : source centrale signee (`licenses.json`, `licenses.json.sig`)
  et outil admin `sign.py` (cle privee hors depot).
- `tools/make_sha256sums.sh` : genere `SHA256SUMS` apres modification.
- `tests/` : tests locaux (`test_core.py`, `test_panel_api.py`, `test_bot.py`,
  `test_console.py`, `test_license.py`, `test_update.py`, fixtures signees).

## Tests locaux

- `tests/test_core.py` : 17 tests (base, roles, quotas, comptes Xray/SSH,
  configurations, PATH, ports, format `chpasswd`, ports du Xray du serveur
  ignores a la restauration, sauvegarde/restauration chiffree, Telegram).
- `tests/test_panel_api.py` : 7 tests (session, CSRF, erreurs, actions API,
  licence HTTP, certificats, mises a jour, permissions).
- `tests/test_bot.py` : 7 tests (premiere visite, demande d'acces, creation,
  liste/detail/suspension/suppression, recherche, messagerie/cloture/echecs,
  roles et demandes).
- `tests/test_console.py` : 9 tests (cadres UTF-8/ASCII, creation via menu,
  ports, clear reel, saisie invalide, blocage licence, sections, routes nginx,
  CLI).
- `tests/test_license.py` : 8 tests (cle valide, plusieurs IP, IP refusee, cle
  inconnue/suspendue/format, cache signe, panne GitHub, expiration, 7 jours,
  prolongation, auto-desinstallation apres sauvegarde, CLI, signature source).
- `tests/test_update.py` : 6 tests (versions, minimum obligatoire, metadonnees
  refusees, simulation auto, refus si licence invalide, CLI).
- `bash -n` sur les scripts shell, `py_compile` sur les fichiers Python.

### Validation effectuee sur un VPS reel (Ubuntu 22.04, v1.3.0)

- Mise a jour reelle depuis la version precedente : sauvegarde code + base,
  verification SHA-256 de tous les fichiers, installation, migrations, controle
  sante (panel, HTTPS local, `nginx -t`, Xray, licence) ; rollback teste et
  corrige (fichier `version` restaure, licence obligatoire).
- Licence production valide, cache signe, tolerance panne source, cle inconnue
  refusee, autre IP refusee, timers systemd `continent-auto-update` et
  `continent-license` en succes.
- Panel via nginx HTTPS : page, en-tetes de securite, connexion owner et
  revendeur, 43 verifications API (comptes VMess/SSH creees puis supprimees,
  sauvegarde chiffree, droits refuses aux revendeurs, licence, certificats).
- Sauvegarde chiffree reelle et restauration dans un repertoire isole (base,
  configs et domaine preserves, 0 configuration desactivee, base live intacte).
- Terminal en PTY : `clear` reel, saisies `01`/`04`, 3 erreurs, wrappers
  unifies, menu SSH automatique non declenche en non interactif et desactivable.
- Services : UDP Custom repare (binaire authentique verifie SHA-256, ecoute
  36712/udp), SlowDNS (dnstt compile, actif sur 5300/udp, cle generee),
  Xray actif avec les 8 configurations, nginx, panel, OpenVPN, ZIVPN, etc.
- Anciennes taches cron du projet (`re_otm` reboot, `xp_otm`) et `unset HISTFILE`
  retires ; sauvegardes conservees dans `/var/backups/continent/`.

## Limites connues

- Le bot Telegram n'a ete teste qu'avec un faux client Telegram local (aucun
  appel reel a l'API Telegram, aucun token configure sur le VPS).
- Le rendu visuel du panel n'a pas ete controle dans un navigateur (tests HTTP,
  en-tetes, API et validation syntaxique JavaScript uniquement).
- Les connexions clientes reelles (Xray/SSH/OpenVPN/etc.) ne sont pas testees
  par des clients tiers dans ce depot.
- SlowDNS : le service dnstt ecoute sur 5300/udp et la redirection 53/udp est
  en place, mais l'enregistrement DNS public `ns-<domaine>` (A/NS) doit etre
  configure chez le fournisseur DNS du domaine (ex. Cloudflare) pour que les
  clients resolvent le tunnel DNS.
- Sur le VPS audite, `ufw` etait inactif (regles iptables du projet et fail2ban
  actifs) : l'etat existant n'a pas ete modifie pour eviter tout verrouillage.
- La cle privee de signature des licences reste hors du depot et n'est pas
  stockee sur le VPS ; la signature d'une nouvelle licence se fait depuis un
  poste d'administration avec `license/sign.py`.
- Non implementes dans le backend unifie : TUN, Hysteria 1, IKEv2/IPsec, L2TP,
  PPTP, SSTP, OpenConnect. OpenVPN, SlowDNS, ZIVPN et UDP Custom sont installes
  par les scripts moteurs et presents dans la carte des ports.
- La migration d'une sauvegarde vers un autre VPS adapte la base et les
  configurations, mais les certificats TLS et le token du bot sont a regenerer.

## Historique

- 2026-12 : version 1.3.0 — licence centralisee signee, installation licence
  avant domaine, terminal par categories avec clear/1-01, panel ocean avec
  licence/domaine/certificats, menu SSH automatique, mises a jour automatiques
  systemd verifiees SHA-256, corrections moteurs (acme.sh, nginx, cron reboot,
  PAM, HISTFILE), tests licence/update.
- 2026-12 : backend unifie SQLite, panel ocean, bot complet, terminal cadre,
  sauvegarde/restauration, mise a jour sure, scripts obfusques remplaces.
- 2026-10-10 : version initiale du script.

By 🜲 PPS TECH 🜲 — Auto Script By Continent Team
