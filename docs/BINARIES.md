# Binaires externes — liste exacte

Ces fichiers sont **indispensables** au fonctionnement des protocoles. Ils sont **déjà commités dans le dépôt** (`module/bin/`, poussés sur `main` le 2026-12-25, Xray v26.12.22 + sing-box v1.14.11) : un simple `git clone` les apporte, et l'installateur VPS fonctionne **100 % hors ligne** pour les protocoles.

Pour les **re-télécharger ou les mettre à jour**, la procédure réelle et testée est documentée ci-dessous (et dans le README, section « Binaires de protocoles »).

## Fichiers requis

| # | Nom exact du fichier | Version | Source officielle | Utilité | Dossier cible | Nom dans le dépôt |
|---|---|---|---|---|---|---|
| 1 | `Xray-linux-64.zip` | dernière stable résolue par redirect GitHub (`XTLS/Xray-core`) | `https://github.com/XTLS/Xray-core/releases/latest` → asset `Xray-linux-64.zip` | Moteur VLESS, VMess, Trojan, SOCKS, Shadowsocks, Hysteria, MASQUE, transports XHTTP/gRPC/WS/RAW/mKCP | `module/bin/` | `module/bin/Xray-linux-64.zip` |
| 2 | `sing-box-<ver>-linux-amd64.tar.gz` | dernière stable résolue par redirect (`SagerNet/sing-box`) | `https://github.com/SagerNet/sing-box/releases/latest` → asset `sing-box-<ver>-linux-amd64.tar.gz` | Moteur Hysteria2, TUIC, WireGuard, AnyTLS, ShadowTLS, Naive, Mieru, SS2022 | `module/bin/` | `module/bin/sing-box.tar.gz` |
| 3 | `SHA256SUMS` | généré | — | Vérification d'intégrité (l'installateur refuse en cas de mismatch) | `module/bin/` | `module/bin/SHA256SUMS` |
| 4 | `xray.version` / `sing-box.version` | — | — | Versions installées (anti-rollback) | `module/bin/` | idem |

## Procédure réelle (Windows — testée le 2026-12-25)

Prérequis : Git pour Windows installé (il fournit **Git Bash** — ne PAS lancer `bash` depuis CMD, cela appelle WSL sans distribution et échoue).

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

Points critiques (appris en réel) :
- `core.autocrlf=false` sinon les fins de ligne Windows (CRLF) cassent les scripts bash ;
- les commandes git se lancent **dans le dossier du dépôt cloné**, jamais ailleurs ;
- `git config user.name/user.email` est obligatoire avant le premier commit (sinon « Author identity unknown ») ;
- si le dépôt est déjà cloné : faire d'abord `git pull origin main` pour récupérer la dernière version du script ;
- le push se fait sur **`main`** (`git push origin main`).

## Procédure Linux / macOS

```bash
git clone https://github.com/codetechapp/CONTINENT-TUNNEL.git && cd CONTINENT-TUNNEL
bash tools/fetch-bundles.sh
git add module/bin && git commit -m "bundles" && git push origin main
```

## Ce que fait le script (v2, corrigé)

- résout les dernières versions **sans l'API GitHub** (redirect `/releases/latest` — l'API anonyme est limitée à 60 requêtes/h par IP et un tag vide produisait une URL cassée → 404) ;
- télécharge avec `--retry 3`, écrit `SHA256SUMS` ;
- en cas d'échec : retente avec les **versions épinglées** (Xray v26.12.22, sing-box v1.14.11), puis affiche les **URLs de secours à ouvrir dans un navigateur** (certains FAI bloquent le serveur d'assets GitHub) ;
- ne laisse jamais de fichier partiel corrompu.

Secours manuel : ouvrir les deux URLs affichées par le script dans un navigateur, déposer les fichiers dans `module/bin/` sous les noms exacts `Xray-linux-64.zip` et `sing-box.tar.gz`, puis `git add module/bin && git commit -m "bundles" && git push origin main`.

## Déjà présents dans le dépôt (fournis par le projet)

| Fichier | Rôle |
|---|---|
| `module/udp-custom-linux-amd64` | Moteur UDP-Custom |
| `module/newudpgw` | Serveur UDP gateway |
| `module/ws-stunnel` / `ws-stunnel.service` | SSH over WS via stunnel |
| `module/dropbear-ws.py` | Dropbear WebSocket (bridge local 127.0.0.1) |
| `module/openvpn-wss.py` | OpenVPN over WS |
| `module/proxy3.js` | Proxy OHP |
| `module/config.json`, `xray_config_full.json`, `udp_config.json` | Configs de base (installées telles quelles : JSON valide) |
