# CONTINENT TUNNEL — Matrice de compatibilité Ubuntu

| Ubuntu | Python système | Python requis | PostgreSQL | Xray | Limites |
|---|---|---|---|---|---|
| 18.04 | 3.6 | 3.8 en venv (`/opt/ct/venv`) | 10 (apt) / 12 (PGDG) | Version récente non garantie | venv obligatoire, pas de remplacement du Python système |
| 20.04 | 3.8 | 3.8+ | 12 | ✅ v25.x | Cible principale |
| 22.04 | 3.10 | 3.10+ | 14 | ✅ | Cible principale |
| 24.04 | 3.12 | 3.10+ | 16 | ✅ | Cible principale |

- **Dépendances système :** nginx, dropbear, stunnel5, squid, openvpn, fail2ban, vnstat, certbot, iptables-persistent, chrony, curl, jq, unzip.
- **Moteurs VPN :** Xray (VLESS/VMess/Trojan/SOCKS/SS, WS+gRPC+XHTTP si supporté), SSH/Dropbear/WS/TLS, Hysteria2, UDP-Custom, ZiVPN, SlowDNS.
- **Ports :** 80 (ACME + NTLS), 443 (TLS + panel via reverse proxy/SNI), 2082/2083/2086/2087 (custom path), 3128/8080 (Squid), 1194/2200 (OpenVPN), 8000 (OHP), 5667 (ZiVPN). Détection des conflits avant écoute, jamais de modification silencieuse.
- **Clients testés :** v2rayNG, Streisand, OpenVPN Connect, HTTP Custom (à valider en Étape 5).
