# CONTINENT TUNNEL

**VPN provisioning suite — 🜲 PPS_TECH 🜲**

Protocoles : VLESS, VMess, Trojan, SOCKS, Shadowsocks, SSH/Dropbear/WS, Hysteria, Hysteria2, TUIC, WireGuard, AnyTLS, ShadowTLS, Naive, Mieru, OpenVPN, UDP-Custom, SlowDNS, ZiVPN, Squid, OHP.

---

## Installation (commande unique)

Sur le VPS (Ubuntu 18.04+ / Debian 10+, root) :

```bash
apt update && apt install -y git && git clone https://github.com/codetechapp/CONTINENT-TUNNEL.git && cd CONTINENT-TUNNEL && chmod +x pps.sh installer/install.sh && ./installer/install.sh
```

Puis reboot : `menu` ouvre le terminal, `http://IP_VPS:8443/` le panel web.

---

## ⚠️ CE QUE TU DOIS REMPLACER AVANT DE LANCER

### 1. Ta clé de licence + IP du VPS autorisée — **sur GitHub**

Fichier **`module/runway.json`** de ce dépôt, branche `main` → ✏️ Modifier → Commit.

```json
[
  { "key": "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX", "ips": ["IP_PUBLIQUE_DU_VPS"], "expires": "2026-12-31", "note": "client A" }
]
```

- `key` : ta clé (5 blocs de 5 caractères) — c'est celle demandée à l'installation
- `ips` : **IP publique du VPS autorisée** (l'installation refuse toute autre IP)
- `expires` : `AAAA-MM-JJ`

> ⚠️ Le fichier actuel est un **exemple** (`0.0.0.0`) : **remplace-le par tes vraies valeurs avant de lancer**.

### 2. Ton domaine (DNS)

Enregistrement `A` : `ton-domaine.com → IP_DU_VPS`, **avant** l'installation (vérifié 5× sur 1.1.1.1/8.8.8.8/9.9.9.9).

### 3. Les bundles de protocoles (UNE SEULE FOIS, hors VPS)

Sur **ta machine** avec internet :

```bash
bash tools/fetch-bundles.sh
git add module/bin && git commit -m "bundles" && git push
```

Cela télécharge **Xray** + **sing-box** dans `module/bin/` (SHA256 vérifié). L'installateur lit **uniquement ces fichiers locaux** — aucune recherche en ligne de protocoles pendant l'installation.

### 4. Secrets (jamais en clair)

- Mot de passe PostgreSQL : remplace `change-me` dans `installer/continent-backend.service` et le `CREATE ROLE` de `installer/install.sh` (génère avec `openssl rand -hex 16`)
- `CT_JWT_SECRET` : génère `openssl rand -hex 32` et mets-le dans l'environnement du service
- **Jamais** de mot de passe panel stocké en clair — reset uniquement par le super-admin

---

## 🧭 COMPORTEMENT ATTENDU (spécification exécutable)

### Panel web (`prototype-panel/` pour la validation visuelle, `backend/` pour la logique)
- **Connexion** : username `@unique`, mot de passe ≥6, hash bcrypt, session **1h d'inactivité**, CSRF, anti-brute-force progressif (5 échecs → 5s → 15s → croissant, reset à minuit Africa/Douala, jamais de blocage permanent)
- **Langues** : anglais par défaut, français sélectionnable, changement immédiat sans reconnexion, mémorisé
- **Thème** : sombre par défaut, clair/sombre mémorisé
- **Couleurs sémantiques partout** : vert = succès, rouge = erreurs/danger/suppression, orange = avertissement/expiration proche, neutre = ordinaire
- **Animations** légères (pages, sidebar, modales, loaders, toasts) + `prefers-reduced-motion`
- **Responsive** smartphone/tablette/desktop
- **Hors-ligne** : pas de déconnexion, écran « connexion interrompue », reprise automatique sans refresh, anti-doublons
- **Erreurs personnalisées** : 404, 500, session expirée, maintenance — jamais d'erreur brute

### Hiérarchie (backend-enforced, jamais seulement frontend)
| Rôle | Peut créer | Quota | Durée max |
|---|---|---|---|
| super-admin | tout | exempt | illimité (1 mois, 3 mois, 1 an, dates libres) |
| admin | revendeurs **uniquement** | attribué par super-admin | 30 j |
| revendeur | sous-revendeurs **seulement si permission accordée individuellement** (désactivée par défaut) | distribuable | 30 j |
| sous-revendeur | clients | distribuable | 30 j |

- **Isolation stricte** : chaque rôle ne voit que sa branche (soi + descendants)
- **Anti-élévation** : impossible de créer un rôle ≥ sien ; seul le super-admin accorde `can_create_sub`
- **Renouvellement** : uniquement à ≤7 jours restants ou après expiration, ≤30 j par renouvellement, uniquement par le créateur (ou super-admin)
- **Expiration revendeur** = suspension propre, clients/configs conservés
- **Le backend refuse 31+ jours même via requête modifiée** (testé)

### Quotas hiérarchiques (octets entiers, PostgreSQL BIGINT)
- Super-admin attribue → distribuable → allocation **atomique** (`UPDATE ... WHERE used+amt <= quota`) — pas de dépassement sous concurrence
- Épuisement = **bloque créations/allocations nouvelles**, ne désactive jamais les clients existants
- Trafic externe non mesurable = affiché « non disponible », jamais inventé

### Configurations (confidentialité)
- Bénéficiaire voit **uniquement le nom** (ex. « ORANGE PREMIUM ») — protocole/PATH/secrets jamais renvoyés
- Protocole/transport/PATH imposés par le super-admin, **appliqués backend** ; PATH uniquement si transport le nécessite (ws/httpupgrade/grpc/xhttp)
- Identifiants générés selon le protocole réel (UUID VLESS, password Trojan, …), conservés sans régénération

### Licences GitHub
- Clé validée **en ligne AVANT domaine et AVANT installation des services**
- Format `XXXXX-XXXXX-XXXXX-XXXXX-XXXXX` ; variables internes discrètes (pas `GITHUB_USERNAME`…)
- Autorisations par IP/installation, permanentes/temporaires, révocations ; signatures crypto + clé publique intégrée (Étape 10)

### Terminal (`terminal/menu.sh`)
- 100 % anglais, ASCII multi-lignes, cadres vert-bleu, signature **uniquement** en présentation
- Fonctionne sans TTY (plain)
- Opérations essentielles sans panel/bot : dashboard, clients, users, configs, quotas, stats, settings

### Bot Telegram (`bot/ppsbot.py`)
- Anglais par défaut, **même backend, même BDD, mêmes permissions** — aucune logique indépendante, aucun contournement
- Liené token + ID super-admin depuis le terminal

### Installation (`installer/install.sh`)
- **Transactionnelle** : jalon dans `/etc/ct/install.state`, reprise au dernier jalon validé
- M1 OS → M2 **licence** → M3 **bundles locaux (SHA256)** → M4 domaine → M5 services (backup nginx/xray/systemd avant modification) → M6 backend PostgreSQL → M7 vérification
- SSH jamais coupé (aucune modification sshd sans procédure de secours)
- Désinstallation : confirmation forte + sauvegarde

### Sécurité
- Hash bcrypt, sessions, CSRF, RBAC, HTTPS, CSP, journaux sans secrets
- Erreurs jamais exposées ; liens client lecture seule = jeton hashé révocable

---

## Comportement du legacy `pps.sh` (v1 conservé)

Vérifie root/OS → licence en ligne → domaine DNS → apt + nginx/dropbear/stunnel/squid/openvpn → engines locaux → webpanel → menu → cron → reboot. Voir `docs/AUDIT.md` pour le diagnostic complet.

## Tests (réels)

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && ../.venv/bin/python -m pytest tests/ -q
```

**19 tests** : hash, hiérarchie, isolation, anti-élévation, 30j, renouvellement 7j, quotas atomiques, matrice protocoles, PATH conditionnel, URI, format licence.

## Documentation

`docs/AUDIT.md` · `docs/ARCHITECTURE.md` · `docs/PROTOCOLS.md` · `docs/COMPATIBILITY.md` · `docs/OBFUSCATION.md`

---

🜲 PPS_TECH 🜲 — CONTINENT TUNNEL
