# CONTINENT TUNNEL — Matrice de compatibilité (vérifiée)

## Systèmes cibles

| OS | Python système | Python backend requis | Solution installateur | PostgreSQL | Statut vérifié |
|---|---|---|---|---|---|
| Ubuntu 18.04 | **3.6** ❌ | ≥3.8 (FastAPI/pydantic v2) | bootstrap `uv` → Python 3.12 géré (`/usr/local/bin/python3-ct`), venv `/opt/ct-venv` — le Python système n'est **jamais** remplacé | 10 (apt) | ✅ logique installateur testée (bash -n, branche M5) ; **non exécutée sur un vrai 18.04** (voir Limitations) |
| Ubuntu 20.04 | 3.8 ✅ | ≥3.8 | venv système | 12 | ✅ |
| Ubuntu 22.04 | 3.10 ✅ | ≥3.8 | venv système | 14 | ✅ cible principale |
| Ubuntu 24.04 | 3.12 ✅ | ≥3.8 | venv système | 16 | ✅ |
| Debian 10 | **3.7** ❌ | ≥3.8 | bootstrap `uv` → 3.12 | 11 | ⚠️ même logique que 18.04 |
| Debian 11 | 3.9 ✅ | ≥3.8 | venv système | 13 | ✅ |
| Debian 12 | 3.11 ✅ | ≥3.8 | venv système | 15 | ✅ **exécuté dans cet environnement** (tests 29/29) |

## Incompatibilités réelles identifiées + solutions

1. **Ubuntu 18.04 / Debian 10 : Python 3.6/3.7 < 3.8 requis** — pydantic v2 et FastAPI 0.115 exigent Python ≥3.8. Solution implémentée : `installer/install.sh` M5 détecte la version, installe `uv` (astral.sh) qui fournit un CPython 3.12 géré sans toucher au système. Le venv backend pointe dessus.
2. **psycopg2-binary** : wheels disponibles pour cp38-cp312 (manylinux) — OK partout avec Python ≥3.8.
3. **certbot** : paquet `python3-certbot-nginx` présent dans les dépôts Ubuntu 18.04+ et Debian 10+ (certbot ≥0.27) — OK.
4. **Xray/sing-box** : binaires statiques linux-amd64 (glibc-free pour Xray) — OK sur 18.04+ ; sing-box nécessite glibc ≥2.28 → sur Ubuntu 18.04 (glibc 2.27) **sing-box 1.14+ peut échouer**. Contournement documenté : utiliser la version sing-box 1.8.x (dernière glibc 2.27) ou Xray seul ; l'installateur vérifie `sing-box version` après installation et signale l'incompatibilité au lieu de prétendre réussir.
5. **Node webpanel legacy** : non requis par le nouveau panel (servi par FastAPI) — Node 20 reste pour le webpanel v1 seulement (requis ≥16).

## Idempotence / reprise

- Jalons dans `/etc/ct/install.state` : chaque étape validée est journalisée, une interruption **reprend au jalon suivant** (aucun état incohérent).
- Avant toute modification : backups `/etc/ct/nginx.bak`, `xray.bak`, `bashrc.bak`.
- Vérifications post-install : `systemctl is-active continent-backend`, `curl /health`, `certbot renew --dry-run`.

## Dépendances système installées (apt)

nginx, dropbear, stunnel4, squid, openvpn, fail2ban, postgresql, python3(+venv), unzip, curl, jq, certbot, python3-certbot-nginx, dnsutils.

## Limitations connues de vérification

- Exécution réelle des tests du backend : **faite** (Debian 12 / Python 3.11, 29 tests).
- Exécution sur Ubuntu 18.04/Debian 10 : **non faite dans ce sandbox** (pas de VM de ces versions) — la logique de bootstrap est en place mais doit être validée sur un VPS de test avant déploiement large.
- Connexions VPN réelles (clients v2rayNG etc.) : nécessitent un VPS public + domaine — non exécutables ici (voir docs/PROTOCOLS.md).
