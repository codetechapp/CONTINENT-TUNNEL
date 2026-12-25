# CONTINENT TUNNEL

**VPN provisioning suite — 🜲 PPS_TECH 🜲**

Protocoles : VLESS, VMess, Trojan, SOCKS, Shadowsocks, SSH/Dropbear/WS, Hysteria, Hysteria2, TUIC, WireGuard, AnyTLS, ShadowTLS, Naive, Mieru, OpenVPN, UDP-Custom, SlowDNS, ZiVPN, Squid, OHP.

---

## Installation — une seule commande

Sur le VPS (Ubuntu 18.04+ / Debian 10+, root) :

```bash
apt update && apt install -y git && git clone https://github.com/codetechapp/CONTINENT-TUNNEL.git && cd CONTINENT-TUNNEL && chmod +x installer/install.sh && ./installer/install.sh
```

L'installateur demande **tout** à l'écran (aucun fichier à modifier avant) :
1. **Clé de licence** (validée en ligne, AVANT domaine et services)
2. **Domaine** du panel (vérifie le pointage DNS, 5 essais)
3. Certificat **HTTPS automatique** (certbot + renouvellement auto) — échec = message précis, rien de faux n'est déclaré
4. **Identifiants super-admin** (nom + mot de passe choisis pendant l'install)
5. Mot de passe PostgreSQL **généré automatiquement** (jamais dans le dépôt)

Puis reboot → `menu` (terminal) et `https://ton-domaine/` (panel).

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

### 2. Binaires de protocoles (UNE commande, sur ta machine)

```bash
bash tools/fetch-bundles.sh
git add module/bin && git commit -m "bundles" && git push
```

Télécharge Xray + sing-box dans `module/bin/` avec SHA256. Détail complet : **`docs/BINARIES.md`** (nom, version, source, utilité, dossier).

---

## Structure du dépôt

```
pps.sh              — installateur v1 (legacy, conserve les protocoles existants)
installer/          — install.sh (transactionnel, HTTPS, 9 jalons) + uninstall.sh
backend/            — FastAPI + PostgreSQL (API unique panel/terminal/bot)
panel/              — SPA web réelle (toutes les actions appelées le serveur)
terminal/menu.sh    — console anglaise (ASCII, sans TTY)
bot/ppsbot.py       — Telegram (mêmes API/permissions, aucun contournement)
core/ menu/ module/ — moteurs et menus protocoles (v1)
tools/              — fetch-bundles.sh (binaires), traffic_collector
docs/               — AUDIT, ARCHITECTURE, PROTOCOLS, COMPATIBILITY, BINARIES, OBFUSCATION
```

## Configuration & maintenance

| Action | Commande |
|---|---|
| Ouvrir le terminal | `menu` |
| Panel | `https://ton-domaine/` |
| Statut services | `systemctl status continent-backend nginx certbot` |
| Renouvellement TLS | automatique (`certbot timer`) — test : `certbot renew --dry-run` |
| Journal d'audit | panel → ou `GET /api/audit/` (super-admin) |
| Comptabilisation trafic | `tools/traffic_collector.py` (parses Xray access log → BDD) |
| Sauvegarde BDD | `pg_dump -U continent continent > backup.sql` |
| Désinstallation | `installer/uninstall.sh` (confirmation "UNINSTALL" + backup) |

## Tests réels exécutés

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && ../.venv/bin/python -m pytest tests/ -q
```

**Résultat : 29 passed** (Debian 12 / Python 3.11) :
- cycle de vie client complet (create → list → suspend → resume → quota → credentials → delete)
- entrées invalides refusées (pas de `@`, jours négatifs, 31 j pour non-super, quota géant, port 99999)
- quotas distribués réels (attribué 50 GB → distribué 20 GB → restant 30 GB)
- règles de rôles (admin ne crée pas admin ; revendeur ne crée pas sous-revendeur ; permission jamais automatique)
- changement de rôle conserve les clients
- contrôle super-admin (reset mot de passe, suspension, suppression bloquée si enfants)
- isolation de branche (admin A ne voit pas admin B)
- bannière SSH réelle (`0 B / 40 GB`, utilisateur inconnu = message générique)
- journal d'audit (création + consultation identifiants) ; non-super refusé
- confidentialité configs (le revendeur ne reçoit que `{id,name}`)
- syntaxe : `bash -n` sur tous les scripts, `node --check` sur le panel

Testé aussi en bout à bout (serveur réel + curl) : health, login 401/200, panel servi, CRUD client, comptes groupés, bannière.

## Limitations connues

1. **Connexions VPN réelles** (v2rayNG, OpenVPN Connect…) : nécessitent un VPS public + domaine — non exécutables dans le sandbox de dev. Les configs générées sont structurellement valides (mêmes schémas que les docs officielles Xray/sing-box) mais la validation finale « Étape 5 » reste à faire sur VPS.
2. **Comptabilisation trafic** : réelle via Xray access log (jamais inventée) ; SSH = bannière `issue`/profile.d ; **protocoles sans bannière serveur** (VLESS/VMess/Trojan/UDP : le serveur ne peut pas afficher de message côté client — limitation documentée, pas simulée).
3. **Ubuntu 18.04 / Debian 10** : bootstrap Python 3.12 via `uv` en place, mais non exécuté sur ces OS ici (voir `docs/COMPATIBILITY.md`).
4. **sing-box sur glibc 2.27** (Ubuntu 18.04) : peut échouer — l'installateur vérifie et signale au lieu de prétendre réussir.
5. **webpanel v1** (`module/webpanel`) : conservé pour compatibilité ; le panel officiel est `panel/` (nouveau).

## Documentation

`docs/BINARIES.md` · `docs/AUDIT.md` · `docs/ARCHITECTURE.md` · `docs/PROTOCOLS.md` · `docs/COMPATIBILITY.md` · `docs/OBFUSCATION.md`

---

🜲 PPS_TECH 🜲 — CONTINENT TUNNEL
