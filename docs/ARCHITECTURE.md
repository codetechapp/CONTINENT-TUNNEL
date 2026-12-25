# CONTINENT TUNNEL — Architecture cible (Étape 2)

## 1. Principes

- **3 langages max :** Python (backend + bot + trafic), Bash (installateur + opérations système), JavaScript/TypeScript (frontend panel uniquement).
- **1 backend, 3 interfaces :** panel web, terminal, bot Telegram partagent les mêmes règles métier et le même RBAC.
- **1 base de données :** PostgreSQL (octets entiers, UTC, migrations versionnées, FK, index).
- **Moteurs VPN découplés :** Xray, SSH/Dropbear, Hysteria2, UDP-Custom, ZiVPN, SlowDNS — pilotés par le backend, jamais par édition `sed` du JSON.
- **Code livré lisible**, prêt pour obfuscation ultérieure (voir `docs/OBFUSCATION.md`).

## 2. Composants

```
┌─────────────────────────────────────────────────────────┐
│  Panel Web (React SPA, EN/FR, dark/light)               │
│  Terminal (Bash, EN only, 2 commandes)                  │
│  Bot Telegram (Python, EN/FR)                           │
└──────────────────┬──────────────────────────────────────┘
                   │ HTTPS / API REST + SSE
┌──────────────────▼──────────────────────────────────────┐
│  Backend Python (FastAPI) — source de vérité unique     │
│  Auth JWT + RBAC + hiérarchie + durées + quotas         │
│  Licences GitHub (signées) + MAJ + maintenance          │
└──────┬──────────────────┬──────────────────┬────────────┘
       │                  │                  │
  PostgreSQL        Service trafic     Moteurs VPN
  (migrations,      (collecte Xray     (Xray API,
   transactions,     StatsService,       SSH, Hysteria2,
   sauvegardes)      suspension auto)    UDP, ZiVPN...)
```

- **Backend** reste opérationnel si une interface tombe.
- **Service trafic** indépendant (systemd), collecte les compteurs Xray (`StatsService`), applique quotas, suspend les dépassements.
- **Gestionnaire licences** : validation en ligne via fichiers signés GitHub (voir §6).

## 3. Base de données (PostgreSQL)

Tables principales : `users` (super_admin/admin/reseller/sub_reseller/client), `user_hierarchy` (parent_id, branch), `vpn_configs` (nom, protocole réel, PATH, ports, local/externe, mot de passe de verrouillage), `config_assignments`, `clients` (identifiants chiffrés, expiry UTC, quota_bytes BIGINT), `traffic_usage` (octets entiers), `quotas`, `licenses`, `audit_logs`, `sessions`, `client_links` (tokens hashés), `settings`.

- `password_hash` (argon2/bcrypt), jamais en clair. Username **obligatoirement avec `@`**, unique, password ≥ 6.
- Expiry en `TIMESTAMPTZ`, consommations en `BIGINT` octets, pas de float.
- Migrations versionnées (Alembic), sauvegardes `pg_dump` + restauration testée.

## 4. Hiérarchie et durées (règles backend, pas frontend)

- **Super-admin :** tous droits, durées illimitées, fenêtre de renouvellement ignorée, accès global.
- **Admin :** crée uniquement des **resellers** (jamais d'admin), ne peut pas autoriser sub-resellers.
- **Reseller :** ne crée pas de reseller par défaut ; permission `can_create_sub` désactivée par défaut, activable **uniquement** par super-admin.
- **Durées acteurs limités :** max **30 jours** par création/renouvellement, renouvellement autorisé uniquement si **≤ 7 jours** restants ou expiré, par le **créateur** uniquement. Backend refuse toute tentative (31 jours, >7 jours) même via requête modifiée.
- **Expiration reseller :** suspension panel, clients conservés, pas de suppression auto.
- **Isolation de branche :** `parent_id` + requêtes filtrées par descendant ; super-admin seul voit tout.

## 5. Configurations confidentielles

- Super-admin définit : nom (ex. `ORANGE PREMIUM`), protocole réel, PATH, ports, transport, local/externe.
- Admin/reseller ne voient que le **nom** (API ne renvoie jamais protocole/PATH/secrets). Création client : sélection par nom → backend génère UUID/mot de passe selon protocole réel, applique PATH/ports imposés.
- Identifiants conservés (pas de régénération à la consultation), régénération volontaire journalisée.
- Rubrique **Configurations** : cartes avec Modifier / Verrouiller par mot de passe / Déverrouiller / Assigner / Désassigner. Attribution hiérarchisée avec aperçu du nombre de comptes, migration contrôlée avec rollback.

## 6. Licences via GitHub (sans API privée)

- Installateur : **licence d'abord** (format `XXXXX-XXXXX-XXXXX-XXXXX-XXXXX`, validation format + validation en ligne + IP VPS + autorisation), **puis** domaine.
- Dépôt GitHub du propriétaire héberge : `licenses/permanent.json`, `licenses/temporary.json`, `licenses/revoked.json`, `maintenance.json`, `releases/manifest.json` — **tous signés Ed25519** (clé privée chez propriétaire, clé publique intégrée).
- Variables internes discrètes (pas `GITHUB_USERNAME`) pour reconstituer l'URL. Aucune clé en clair dans le dépôt public.
- Politiques : **Conservation** (limite fonctions, garde données) ou **Désinstallation** (sauvegarde + journal + désinstallation contrôlée). Période de grâce configurable si GitHub indisponible. Reprise d'installation au dernier jalon validé (preuve signée à durée limitée).

## 7. Mises à jour et maintenance

- Manifestes signés, paquets vérifiés (checksum + signature), anti-rollback, installation atomique, sauvegarde, health-check, rollback auto. Pas d'exécution aveugle de scripts distants.
- Maintenance depuis GitHub : panel / bot / gestion / VPN complet — le panel seul ne coupe pas les VPN.

## 8. Sécurité

- Hash argon2, anti-brute-force progressif (5 échecs → 5s, puis 15s, +), compteur persistant, reset quotidien `Africa/Douala`, par IP + compte, jamais de blocage permanent.
- Sessions 1h d'inactivité, CSRF, validation serveur, SQL paramétré, RBAC, isolation branche, CSP, HTTPS, journaux sans secrets, permissions fichiers strictes.
- Liens client lecture seule : token aléatoire 32 octets, stocké hashé, révocable, expirable.

## 9. Ubuntu / Python / moteurs (matrice)

| Ubuntu | Python | PostgreSQL | Xray | Notes |
|---|---|---|---|---|
| 18.04 | 3.6→3.8 (venv, pas de remplacement système) | 10/12 via apt | Xray récent non garanti | Support limité, venv obligatoire |
| 20.04 | 3.8 | 12 | ✅ | Cible principale |
| 22.04 | 3.10 | 14 | ✅ | Cible principale |
| 24.04 | 3.12 | 16 | ✅ | Cible principale |

Détails, incompatibilités et solutions : `docs/COMPATIBILITY.md`.

## 10. Obfuscation (future)

Modules obfusquables séparément : backend Python, bot, scripts Bash critiques. Précautions : pas d'imports dynamiques, pas de `eval`, noms stables pour entrées systemd. Détails : `docs/OBFUSCATION.md`.

## 11. Références design

Inspiration fonctionnelle (organisation, ergonomie, stats) de **X-UI** et **X-NET/XNET** — sans copie de logos, identité ou code. Identité propre **CONTINENT TUNNEL** + signature discrète **🜲 PPS_TECH 🜲** (sidebar footer fixe, terminal principal uniquement).

## 12. Prochaines étapes

1. **Panel** (`panel/`) — SPA réelle connectée à l'API : design, i18n, thèmes, règles de renouvellement/confidentialité, actions serveur.
2. Backend PostgreSQL + RBAC + durées + licences.
3. Protocoles + trafic réel + quotas.
4. Panel/terminal/bot intégrés au backend.
5. Installateur transactionnel + GitHub MAJ/maintenance.
6. Tests complets + documentation + zip final sur le dépôt.
