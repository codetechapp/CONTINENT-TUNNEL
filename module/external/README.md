# Fichiers externes rapatriés

Ce dossier contient les composants téléchargés auparavant depuis des liens externes.
Les scripts du projet les lisent uniquement depuis ce dépôt, avec vérification SHA-256 quand elle est fournie.

| Fichier | Source | Version | Licence | SHA-256 |
|---|---|---|---|---|
| `xray/Xray-linux-64.zip` | https://github.com/XTLS/Xray-core/releases/download/v26.12.22/Xray-linux-64.zip | v26.12.22 (stable du 22/12/2026) | MPL-2.0 (`xray/Xray-LICENSE`) | `70d9c5eaee8950b117c1a00ee118ae1e65d3bfd4217c7447a4b37b0cb9d7d34e` |
| `xray/Xray-linux-64.zip.dgst` | Même version, empreintes officielles (MD5, SHA1, SHA2-256) | v26.12.22 | - | - |
| `xray/Xray-linux-64.zip.sha256` | Calcul local, vérifié contre `.dgst` | v26.12.22 | - | identique |
| `xray/install-release.sh` | https://raw.githubusercontent.com/XTLS/Xray-install/main/install-release.sh | branche `main` du 26/12/2026 | MPL-2.0 (projet Xray-install) | non figé (script d'installation, plus utilisé par `core/xray.sh`) |
| `zivpn/udp-zivpn-linux-amd64` | https://github.com/zahidbd2/udp-zivpn/releases/download/udp-zivpn_1.4.9/udp-zivpn-linux-amd64 | 1.4.9 | **Aucune licence trouvée** dans le dépôt source (API GitHub : `license: null`). Crédit : zahidbd2/udp-zivpn | `df6658c195882ff2f6cefb44050e8cb2c238ceb2b6e3fbefb931698f4f0519cb` |
| `goodbyeads/GoodbyeAds.txt` | https://raw.githubusercontent.com/jerryn70/GoodbyeAds/master/Hosts/GoodbyeAds.txt | `master` du 26/12/2026 | MIT (`goodbyeads/GoodbyeAds-LICENSE`) | `3ece2c35d8cb86f21c66baf1d6e9077403c8efdc11791dcb1bc47f399689f53f` |
| `goodbyeads/GoodbyeAds-YouTube-AdBlock.txt` | https://raw.githubusercontent.com/jerryn70/GoodbyeAds/master/Extension/GoodbyeAds-YouTube-AdBlock.txt | `master` du 26/12/2026 | MIT | `fe3aa4b3c31370d41f8d5721acd55ee0c20a78ba848fc8b3d8661460564aa7c6` |

| `acme/acme.sh` | https://raw.githubusercontent.com/acmesh-official/acme.sh/master/acme.sh | `master` du 26/12/2026 | GPL-3.0 (`acme/acme-LICENSE`) | `c4fc4833ef922a43c2a639ec93c052a22daeef9e9fe37854159f631b4ef65f83` |
| `go/go1.22.0.linux-amd64.tar.gz` | https://go.dev/dl/go1.22.0.linux-amd64.tar.gz (redirection dl.google.com) | go1.22.0 | BSD-3-Clause (licence Go dans l'archive : `go/LICENSE`) | `f6c8a87aa03b92c4b0bf3d558e28ea03006eb29db78917daec5cfb6ec1046265` |

## Non rapatrié
- Scripts anti-DDoS `ddos.sh`, `ddos.conf`, `LICENSE`, `ignore.ip.list` : `http://www.inetbase.com/scripts/ddos/...` ne répond plus (téléchargement en échec). `core/sshws.sh` les télécharge encore depuis ce site. Il faut les remplacer ou les retirer.
- `module/block-torrent` : introuvable (404) sur le dépôt `codetechapp/CONTINENT-TUNNEL` et dans l'ancien dépôt. `menu/netguard.sh` pointe vers `${SERVER_HOST}/module/domains` pour `/etc/trackers` ; ce fichier `module/domains` existe localement mais n'est pas suivi par git.
- `xray/install-release.sh` : l'empreinte n'est pas figée, car c'est un script de la branche `main` amont. `core/xray.sh` ne l'utilise plus ; il utilise le zip Xray ci-dessus.
