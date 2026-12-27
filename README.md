# 🜲 CONTINENT TUNNEL — 🜲 PPS TECH 🜲

**Auto Script By Continent Team**

Script d'installation et de gestion de tunnels/VPN pour VPS Debian/Ubuntu.
Le panel web, le bot Telegram et le terminal partagent **le meme backend**
(base SQLite unique `/etc/continent/continent.db`), les memes donnees et les
memes controles de droits.

> Le projet est fourni tel quel, sans garantie. Utilisation legale uniquement.
> Les tests de ce depot sont locaux (aucun VPS reel n'a ete utilise).

## Installation (commande unique)

Sur un VPS Debian/Ubuntu frais, en root :

```bash
wget -O /root/continent.sh https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/continent.sh && chmod +x /root/continent.sh && /root/continent.sh
```

### Precautions avant installation

- Utilisez un VPS **dedie et vide** (les scripts moteurs installent nginx, Xray,
  Dropbear, Stunnel, OpenVPN, ZIVPN, etc.).
- Le domaine saisi doit deja pointer (enregistrement DNS A) vers l'IP du VPS.
- Lisez les conditions : refuser arrete l'installation sans aucune modification.
- L'installation ne modifie pas `PATH`, `HOME`, `SHELL`, `LANG`, `TERM`, `USER`
  et ne supprime jamais vos fichiers personnels de `/root` (dont `/root/*.sh`).
- Les identifiants du proprietaire du panel sont ecrits dans
  `/opt/continent_panel/credentials.txt` (`chmod 600`, root uniquement).
- Le bot Telegram s'installe ensuite avec la commande `continent_bot_panel`
  (option 19 du menu). Il demande votre identifiant Telegram et le token du bot.

### Apres installation

- Terminal : `menu` ou `continent` (les deux ouvrent le menu principal).
- Panel web : `https://<domaine>/panel/` (HTTPS uniquement, ecoute locale 8787).
- Commandes directes : `ssh`, `vless`, `vmess`, `trojan`, `socks`, `zivpn`,
  `port`, `domain`, `expiry`, `log`, `continent_bot_panel`, `update`,
  `rollback`, `uninstall`.

## Terminal

Console Python unique (`/opt/continent/console.py`), cadres alignes qui
s'adaptent a la largeur du terminal, repli ASCII (`CONTINENT_ASCII=1`),
couleurs bleu ocean.

Sections : protocoles (SSH/WS, VLESS, VMess, Trojan, Shadowsocks, SOCKS, HTTP,
WireGuard, Hysteria 2, MASQUE, ZIVPN, UDP Custom), tous les comptes,
configurations (ports/PATH), ports & pare-feu, utilisateurs/roles/quotas,
services, panel (identifiants proprietaire), bot Telegram, journaux,
sauvegardes/restauration, domaine, mise a jour, rollback, desinstallation,
redemarrage du VPS.

- Chaque protocole : creer, lister, rechercher, detail (liens de connexion),
  renouveler, suspendre, reactiver, supprimer, quota trafic, mot de passe
  (SSH/UDP/ZIVPN). Les formulaires s'adaptent au protocole.
- Aucune confirmation n'est demandee sauf pour les actions destructives.
- Les erreurs du moteur sont affichees ; aucun faux succes.

## Panel web

SPA bleu ocean clair (degrade, bulles, cartes en verre, coins arrondis, sans
Canvas), servie par `continentpanel.py` derriere nginx en HTTPS.

- Connexion, creation de compte adaptee au protocole, toast de succes puis
  fiche detail devant avec boutons copier par champ et bouton fermer.
- Noms de clients cliquables, aucune donnee JSON brute.
- Toutes les actions passent par `POST /api/<action>` avec en-tete
  `X-Requested-With: continentpanel`, `Content-Type: application/json`, cookie
  de session `HttpOnly; Secure; SameSite=Strict`.
- Droits verifies cote serveur (pas seulement masques dans l'interface) :
  `owner`, `admin`, `reseller`, `sub_reseller`, `client`.
- Protection : PBKDF2-SHA256, verrouillage apres 5 echecs/5 min, CSRF,
  echappement (construction DOM par `textContent`), validation, audit.

## Bot Telegram

Bot d'administration synchronise avec le panel et le terminal.

- Utilisateurs Telegram persistants (id, noms, username, premiere/derniere
  interaction, autorisation) ; une seule notification au super admin a la
  premiere visite, meme apres redemarrage ou doublon.
- Utilisateur non autorise : demande d'acces (message libre) + contact
  proprietaire, une seule notification anti-spam ; le super admin accepte ou
  refuse (l'acceptation cree un utilisateur panel associe).
- Bouton **Messagerie** : liste/recherche d'utilisateurs, fiche, ouverture
  d'une conversation, envoi, historique, reponse, cloture. Une conversation
  cloturee ne recoit plus de reponses ; les echecs d'envoi (utilisateur
  bloque, etc.) sont enregistres et jamais signales comme succes.
- Toutes les fonctions d'administration par role (owner, admin, reseller,
  sub_reseller) avec les memes quotas et controles que le panel.

## Protocoles Xray

Protocoles : VLESS, VMess, Trojan, Shadowsocks, SOCKS, HTTP, WireGuard,
Hysteria 2, MASQUE, Tunnel (configuration seulement, sans comptes).
TUN n'est pas implemente (absent de cette version de Xray).

Transports : RAW, XHTTP, XDrive, mKCP, gRPC, WebSocket, HTTPUpgrade,
Hysteria, MASQUE.
Securites : none, TLS, REALITY (combinaisons validees selon la documentation
officielle Xray, matrice dans `store.XRAY_MATRIX` et `xray_conf.validate_config`).

| Protocole | Transports (securites) |
|-----------|------------------------|
| VLESS | raw (none,tls,reality), xhttp (none,tls,reality), xdrive (none,tls), mkcp (none,tls), grpc (none,tls,reality), websocket (none,tls), httpupgrade (none,tls), hysteria (tls), masque (tls) |
| VMess | raw, xhttp, grpc (none,tls,reality), mkcp (none,tls), websocket, httpupgrade (none,tls), hysteria (tls) |
| Trojan | raw, xhttp, grpc (none,tls,reality), mkcp, websocket, httpupgrade (none,tls), hysteria (tls) |
| Shadowsocks | raw, xhttp, grpc (none,tls,reality), mkcp, websocket, httpupgrade (none,tls) |
| SOCKS | raw, websocket, grpc, httpupgrade, xhttp (none,tls) |
| HTTP | raw, xhttp, grpc (none,tls,reality), mkcp, websocket, httpupgrade (none,tls) |
| WireGuard | none (none) |
| Hysteria 2 | hysteria (tls) |
| MASQUE | masque (tls) |
| Tunnel | raw, xhttp, websocket, grpc, httpupgrade, mkcp (none) |

- La configuration Xray complete est generee depuis la base dans
  `/etc/xray/config.json` (JSON valide, teste par `xray run -test` si le binaire
  est present) ; l'ancien format a marqueurs est migre automatiquement.
- Les routes nginx des configurations partageant 443/80 sont generees dans
  `/etc/nginx/conf.d/continent_routes.conf` et incluses par `nginx.conf`.
- Le PATH est modifiable depuis le terminal et le panel (pas depuis le bot),
  avec validation (vide, `/`, doublon, caracteres interdits) ; le changement
  conserve les comptes et indique le nombre de comptes a mettre a jour cote
  client.

## Ports

- OpenSSH : 22/tcp (toujours 22). Dropbear : 109, 143/tcp par defaut,
  configurables (jamais 22 ; conflit explique si 22 est demande).
- Stunnel5 : 447, 777, 442/tcp. nginx : 80/443/tcp (partage par PATH).
- OpenVPN : 1194/tcp, 2200/udp. OHP : 8000/tcp. Squid : 3128, 8080/tcp.
- SlowDNS : 53/udp et 53/tcp. ZIVPN : 5667/udp. UDP Custom : 36712/udp.
- BadVPN : 7100, 7200, 7300/udp. Panel : 127.0.0.1:8787/tcp.
- Xray API : 127.0.0.1:10085/tcp. Backend SSH WS : 127.0.0.1:2080/tcp.

Le terminal et le panel distinguent port configure, port en ecoute (`ss`) et
regles de pare-feu calculees, avec verification des conflits TCP/UDP separes
(443/tcp et 443/udp peuvent coexister).

## Comptes, roles et quotas

- Roles : `owner` (tout), `admin`, `reseller`, `sub_reseller`, `client`.
- Quotas distincts : jours recus, distribues (sous-revendeurs), consommes,
  restants, comptes actifs / limite ; jamais « illimite » pour un quota limite.
  Operations atomiques (`BEGIN IMMEDIATE`) : pas de quota negatif, pas de
  double creation, pas de depassement concurrent.
- Comptes : creation, liste, recherche, detail, edition, renouvellement,
  suspension, reactivation, suppression (moteur reel), quota trafic, dates,
  statut, configuration, createur. Suppression/suspension retirent reellement
  le client du moteur ; un echec du moteur annule l'operation.

## Sauvegarde et restauration

- Reservees au proprietaire (`owner`).
- Archive `backup-AAAAMMJJ-HHMMSS.tar.gz` ou `.tar.gz.enc` (AES-256-CBC,
  PBKDF2 via openssl). Manifeste avec `format_version` et SHA-256 par fichier.
- Contenu : base (comptes, utilisateurs, quotas, configurations, reglages,
  historique, demandes d'acces, messages) et configuration Xray. Les mots de
  passe des utilisateurs ne sont stockes qu'en PBKDF2 (jamais en clair) ; le
  fichier de configuration du bot (token) et les fichiers de cle TLS ne sont
  pas inclus. L'archive non chiffree contient encore les secrets clients et
  les cles moteur necessaires a la restauration : utilisez une phrase secrete
  pour la chiffrer.
- Restauration : verification d'integrite, confirmation, sauvegarde prealable
  automatique, adaptation au nouveau serveur (domaine conserve, configurations
  en conflit de port desactivees, certificats absents signales), rapport final,
  et retour arriere de la base si l'application echoue.
- Limite : la migration vers un autre VPS necessite de reinstaller les moteurs
  (script d'installation), puis restaurer la sauvegarde ; les certificats TLS
  et le token du bot ne sont pas inclus.

## Mise a jour, rollback, desinstallation

- `update` : sauvegarde code + base, telechargement dans un dossier temporaire,
  verification syntaxique (Python et shell), installation, migrations,
  redemarrage cible (panel, bot si actif, Xray, reload nginx), controle sante
  (`/api/health`, JSON Xray, `nginx -t`), rollback automatique en cas d'echec.
- `rollback` : restaure le code d'avant la derniere mise a jour ou une
  sauvegarde complete (avec confirmation).
- `uninstall` : supprime uniquement les services, commandes, unites systemd et
  fichiers du projet ; ne supprime pas les paquets systeme, ne touche pas a
  `PATH` et ne supprime jamais `/root/*.sh` ni les sauvegardes.

## Structure du depot

- `continent.sh` : installateur.
- `module/` : backend unifie (`store.py`, `continent_core.py`, `xray_core.py`,
  `xray_conf.py`, `configs_core.py`, `ports_core.py`, `ssh_core.py`,
  `zivpn_core.py`, `backup_core.py`, `telegram_api.py`, `continent_cli.py`),
  moteurs de scripts existants (`system_core.py`, `admin_core.py`), services et
  fichiers systeme.
- `menu/` : `continentpanel.py` (panel), `continentbot.py` (bot),
  `console.py` (terminal) et commandes shell claires (plus aucun script
  obfusque ni `eval`).
- `core/` : scripts d'installation des moteurs (Xray, SSH WS, VPN, ZIVPN,
  SlowDNS, UDP, validation).
- `tests/` : tests locaux (`test_core.py`, `test_panel_api.py`, `test_bot.py`,
  `test_console.py`).

## Tests locaux effectues

- `tests/test_core.py` : 15 tests (base, roles, quotas, comptes Xray/SSH,
  configurations, PATH, ports, sauvegarde/restauration chiffree, Telegram).
- `tests/test_panel_api.py` : 5 tests (session, CSRF, erreurs, actions API).
- `tests/test_bot.py` : 7 tests (premiere visite, demande d'acces, creation,
  liste/detail/suspension/suppression, recherche, messagerie/cloture/echecs,
  roles et demandes).
- `tests/test_console.py` : 5 tests (cadres UTF-8/ASCII, creation via menu,
  ports, routes nginx, CLI).
- Verification `bash -n` sur les scripts shell, `py_compile` sur les fichiers
  Python, `nginx -t` local (nginx 1.26 Windows) sur `module/nginx.conf` avec
  routes generees, validation JSON de la configuration Xray.

## Limites connues (non verifiees sur VPS reel)

- Aucun test sur un VPS reel ni avec les vrais binaires Xray/OpenVPN/etc. ;
  les moteurs et services restent a valider sur la machine cible.
- Le binaire Xray du depot n'a pas ete execute ici ; la generation JSON est
  validee structurellement et par les tests locaux.
- Non implementes dans le backend unifie : TUN, Hysteria 1, IKEv2/IPsec, L2TP,
  PPTP, SSTP, OpenConnect. OpenVPN, SlowDNS et les autres services restent
  installes par les scripts moteurs existants et presents dans la carte des
  ports, mais leur gestion de comptes n'est pas encore integree a la base
  unifiee.
- Le bot Telegram n'a ete teste qu'avec un faux client Telegram local (aucun
  appel reel a l'API Telegram).
- La migration d'une sauvegarde vers un autre VPS adapte la base et les
  configurations, mais les certificats TLS et le token du bot sont a regenerer.

## Historique

- 2026-12 : backend unifie SQLite, panel ocean, bot complet, terminal cadre,
  sauvegarde/restauration, mise a jour sure, scripts obfusques remplaces.
- 2026-10-10 : version initiale du script.

By 🜲 PPS TECH 🜲 — Auto Script By Continent Team
