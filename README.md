# CONTINENT TUNNEL

**Script d'installation VPN — 🜲 PPS_TECH 🜲**

Protocoles : VLESS, VMess, Trojan, SOCKS, Shadowsocks, SSH/Dropbear/WS, Hysteria2, TUIC, WireGuard, ZiVPN, SlowDNS, UDP-Custom, OpenVPN, Squid, OHP.

---

## Installation (commande simple)

Sur le VPS (Ubuntu 20.04 / 22.04 / 24.04, Debian 10/11/12, en `root`) :

```bash
apt update && apt install -y git && git clone https://github.com/codetechapp/CONTINENT-TUNNEL.git && cd CONTINENT-TUNNEL && chmod +x pps.sh && ./pps.sh
```

L'installateur va :
1. Vérifier l'OS et les privilèges root
2. **Demander ta clé de licence** (voir § Licence ci-dessous)
3. Demander ton **nom de domaine** (doit pointer vers l'IP du VPS)
4. Installer les services, puis redémarrer le VPS

Après reboot, tape `menu` pour ouvrir le panneau.

---

## ⚠️ AVANT DE LANCER — Ce que tu dois modifier toi-même

### 1. Ta clé de licence + IP du VPS autorisée (sur GitHub)

La licence est contrôlée depuis **ton dépôt GitHub**, branche `main`, fichier `module/runway.json`.

**Où aller :** https://github.com/codetechapp/CONTINENT-TUNNEL → fichier `module/runway.json` → ✏️ Modifier → colle ton contenu → Commit sur `main`.

**Format :**

```json
[
  { "key": "XXXXX-XXXXX-XXXXX-XXXXX-XXXXX", "ips": ["IP_PUBLIQUE_DU_VPS"], "expires": "2026-12-31", "note": "client A" },
  { "key": "YYYYY-YYYYY-YYYYY-YYYYY-YYYYY", "ips": ["IP1", "IP2"], "expires": "2027-03-01", "note": "client B, 2 VPS" }
]
```

- `key` : ta clé (format `XXXXX-...`). C'est elle que l'installateur demandera.
- `ips` : **l'IP publique du VPS autorisé** (une ou plusieurs). Si l'IP ne correspond pas → installation refusée.
- `expires` : date `AAAA-MM-JJ`.
- `note` : libre (pour toi).

> Le fichier est lu en ligne par l'installateur, jamais téléchargé sur le VPS. Ne mets **jamais** de vraie clé dans un dépôt public si tu ne veux pas la partager — utilise un dépôt privé ou une branche privée si besoin. Le fichier actuel `module/runway.json` est un **exemple** avec `0.0.0.0` : remplace-le par tes vraies valeurs **avant** de lancer `./pps.sh`.

### 2. Ton nom de domaine (DNS)

Avant l'installation, pointe ton domaine vers l'IP du VPS :
- Crée un enregistrement `A` : `ton-domaine.com → IP_DU_VPS`
- L'installateur vérifie que le domaine résout bien vers le VPS (plusieurs essais, 1.1.1.1 / 8.8.8.8 / 9.9.9.9). Si non, il refuse de continuer.

### 3. Rien d'autre à modifier dans le code

- `core/license.sh` pointe déjà vers `codetechapp/CONTINENT-TUNNEL/main` — ne le modifie que si tu changes de dépôt.
- Les ports par défaut sont dans `docs/port_info` (lecture seule, info).
- Le panneau web démarre sur `http://IP_VPS:8443/` (fallback 9091-9094).

---

## Utilisation

```bash
menu        # panneau principal
vless       # comptes VLESS
vmess       # comptes VMess
trojan      # comptes Trojan
socks       # comptes SOCKS
ssh         # comptes SSH/WS
zivpn       # ZiVPN
webpanel    # panneau web
uninstall   # désinstallation
```

## Ports par défaut

| Service | TLS | NTLS |
|---|---|---|
| VLESS / VMess / Trojan / SOCKS / SSH WS | 443 | 80 |
| SSH Dropbear | 109 | — |
| Squid | 3128, 8080 | — |
| OpenVPN TCP/UDP | 1194 | 2200 |
| OHP | — | 8000 |
| ZiVPN / UDP-Custom | 5667 / 1-65535 | — |
| Panneau web | 8443 (9091-9094) | — |

## Documentation

- `docs/AUDIT.md` — diagnostic technique complet
- `docs/ARCHITECTURE.md` — architecture cible (refonte)
- `docs/PROTOCOLS.md` — matrice exhaustive des protocoles (Xray / sing-box / SSH)
- `docs/COMPATIBILITY.md` — matrice Ubuntu / Python / moteurs
- `docs/OBFUSCATION.md` — préparation à l'obfuscation
- `prototype-panel/` — prototype interactif du panel (validation visuelle)

---

🜲 PPS_TECH 🜲 — CONTINENT TUNNEL
