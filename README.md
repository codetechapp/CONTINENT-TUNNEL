# 🜲 CONTINENT TUNNEL

- 🜲 CONTINENT TUNNEL is — Free Script
This script is provided free of charge and may be used without a license or domain/IP registration. It is intended for testing purposes only. The author and distributor accept no responsibility for losses, damages, or legal issues arising from its use. Use at your own risk.

### TELEGRAM
- https://t.me/free_surf_by_imran

## Default Ports

### SSH reel (natif)
| Service  | Port | Note |
|----------|------|------|
| OpenSSH  | 22   | SSH natif uniquement (pas de WS) |
| Dropbear | 109, 143 | SSH natif |
| Stunnel5 | 447, 777, 442 | TLS -> 109, TLS -> 22, TLS -> 1194 (OVPN) |

### Partage du port 443 / 80 (nginx, TLS par chemin)
| Service | Transport | Chemin | Backend local |
|---------|-----------|--------|---------------|
| SSH WS / WSS | WebSocket | `/` | 127.0.0.1:2080 -> 127.0.0.1:109 |
| VLESS | WebSocket | `/vless` | 127.0.0.1:14016 |
| VMESS | WebSocket | `/vmess` | 127.0.0.1:23456 |
| Trojan | WebSocket | `/trws` | 127.0.0.1:25432 |
| SOCKS / SS | WebSocket | `/ssws` | 127.0.0.1:30300 |
| VLESS | gRPC | `/vless-grpc` | 127.0.0.1:24456 |
| VMESS | gRPC | `/vmess-grpc` | 127.0.0.1:31234 |
| Trojan | gRPC | `/trojan-grpc` | 127.0.0.1:33456 |
| SOCKS / SS | gRPC | `/ss-grpc` | 127.0.0.1:30310 |
| Panel web | HTTPS | `/panel/` | 127.0.0.1:8787 |
| Fichiers OVPN | HTTPS | `/public/` | /home/vps/public_html/ |

- Le 443 public est tenu par nginx seul. Xray ecoute uniquement en local (127.0.0.1).
- `/panel` redirige vers `/panel/`. Le panel n'est jamais expose en HTTP.
- TLS sur 443, non-TLS sur 80 (memes chemins).

### Autres services
| Service | Port |
|---------|------|
| OpenVPN TCP / UDP | 1194 / 2200 |
| OHP | 8000 |
| Squid Proxy | 3128, 8080 |
| SlowDNS | 53/udp -> 5300 -> 22 |
| ZIVPN UDP | 5667 (5660-5670 rediriges) |
| UDP Custom | 36712 |
| BadVPN UDP | 7100, 7200, 7300 |
| DNS | 443 |

## Scripts
- Tous les scripts `.sh` du depot sont en clair (pas d'obfuscation, pas de `eval`), sauf `menu/expiry.sh`, `menu/trojan.sh` et `menu/domain.sh` qui restent obfusques.

## Info:  
- ✅ All working: The tunnel works fully without issues.  
- ⚠️ Partial: Some features (e.g., SSH over WebSocket) may not work properly.  

## Ubuntu:
- 20 ✅ All working
- 22 ✅ All working
- 24 ✅ All working

## Debian:
- 10 ✅ All working
- 11 ✅ All working
- 12 ✅ All working

## Installation
 
<pre>
<code>wget -O /root/continent.sh https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/continent.sh && chmod +x /root/continent.sh && /root/continent.sh</code>
</pre>

## OS REINSTALL
<pre><code>curl -O https://raw.githubusercontent.com/codetechapp/CONTINENT-TUNNEL/main/reinstall.sh && bash reinstall.sh Debian 10</code></pre>

### Known Bugs (will fix later, too lazy now ☑️)
- Active user count for Xray (VLESS, VMess, Trojan, SOCKS) not displayed correctly
- Automatic deletion of expired accounts not working

## PANEL WEB (HTTPS 443)

- URL : `https://<domaine>/panel/`
- Le panel ecoute en local sur `127.0.0.1:8787` et n'est accessible que via nginx en HTTPS (port 443).
- Identifiants generes a l'installation : `/opt/continent_panel/credentials.txt` (chmod 600).
- Roles : `owner` (tout gerer, y compris les utilisateurs du panel) et `reseller` (creer, renouveler, supprimer des comptes dans la limite de ses jours max).
- Le panel utilise les memes modules que le bot Telegram (`ssh_core`, `xray_core`, `zivpn_core`, `system_core`).
- Session : cookie `HttpOnly`, `Secure`, `SameSite=Strict`. Mots de passe stockes en PBKDF2-SHA256.

## MISE A JOUR ET ROLLBACK

- Mise a jour : commande `update` (sauvegarde automatique avant modification dans `/var/backups/continent/`, 5 dernieres conservees).
- Rollback : commande `rollback` (restaure la derniere sauvegarde et redemarre les services).

## PANEL VIEW

<img src="core/continent_panelview.png" alt="Panel View - CONTINENT TUNNEL" width="600" height="750">

## Changelog

### 📅 [2026-10-10]
- Initial script release

### 📅 [2026-10-10]
- Added support for custom multipath
- Fixed gRPC connection issues
- Updated Nginx configuration (single file)
- Fixed issue where user data could not be saved to JSON file
- Added automatic blocking of torrent sites (BitTorrent traffic, trackers, etc.)  
- Added automatic blocking of adult (pornographic) sites  
- Added ad-blocking functionality (ads, popups, tracking scripts)
- Add new ports for VMESS & VLESS.
- Support custom paths or no path for a specific port.
- Remove NetGuard, Use Default host blocker
- Remove Xray multi-path on ports 443 and 80
- Added OpenVPN support (TCP / UDP / SSL)
- Added Squid Proxy (3128 / 8080)
- Added OHP (Open HTTP Puncher) over TCP

### 📅 [2026-10-10]
- Added support for ZIVPN panel
- Added support for SlowDNS 
- Fixed bug in SSH WebSocket
- Fixed bug in SlowDNS
- Added support for UDP Custom
- Added auto delete expiry account
- Fix Stunnel5
- Fix Dropbear
- Fix ZiVpn
- Upgrade XRAY (Xray-Core-v25.10.15.3)
- Debugging My Lazy Brain.👍
- Fix SSH WebSocket (support lates os)

BY 🜲 CONTINENT TUNNEL
