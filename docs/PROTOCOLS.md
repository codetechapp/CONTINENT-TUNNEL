# CONTINENT TUNNEL — Matrice exhaustive des protocoles VPN

**Sources vérifiées (2026-12-24) :**
- Xray-core / Project X : `xtls.github.io/en/config/transport.html`, `proxy/vless`, `proxy/vmess`, `proxy/trojan` [1](https://xtls.github.io/en/config/transport.html) [2](https://deepwiki.com/XTLS/Xray-core/4-proxy-protocols) [3](https://tunnelhq.com/blog/vless-protocol-explained/) [4](https://tunnelhq.com/blog/vless-transports-compared/)
- sing-box : `SagerNet/sing-box` — `constant/proxy.go`, `include/registry.go`, docs inbound/outbound [1](https://deepwiki.com/SagerNet/sing-box/4-network-interfaces-and-protocols) [2](https://deepwiki.com/SagerNet/sing-box/4.2-tls-configuration) [3](https://www.samnet.dev/learn/guides/singbox-setup/) [4](https://ateo.digital/en/blog/sing-box-prostymi-slovami/) [5](https://en.sing-box.org/faq/)
- SSH WebSocket : RFC 6455, tunneling SSH over WebSocket (HTTP upgrade → WS frames → TCP relay → sshd) [2](https://www.videosdk.live/developer-hub/websocket/ssh-websocket) [5](https://en.wikipedia.org/wiki/WebSocket) [1](https://github.com/blackystrngr/SSHAuto) [3](https://github.com/kcepu877/sc-tunnel)

> **Principe :** protocole ≠ transport ≠ sécurité. Un protocole (VLESS, VMess, Trojan, SSH, Hysteria2…) est transporté via un transport (RAW, WS, gRPC, XHTTP, QUIC…) avec une sécurité (none, TLS, REALITY, Vision). **PATH n'est utilisé que pour WS / HTTPUpgrade / gRPC / XHTTP** (ex. `/vless`, `/vmess`, `/trws`, `serviceName`), jamais pour RAW/QUIC natif. Chaque formulaire n'affiche que les paramètres pertinents.

## 1. Moteurs retenus

| Moteur | Rôle | Version cible | Notes |
|---|---|---|---|
| **Xray-core** (XTLS) | VLESS, VMess (legacy), Trojan, SOCKS, Shadowsocks, Hysteria (QUIC), MASQUE | v25.x / v26.x (officiel, pas de fork non audité) | VMess déprécié depuis v26.1.23 (warning), toujours fonctionnel. gRPC/WS/HTTPUpgrade : warning dépréciation → XHTTP recommandé, mais WS conservé pour CDN/compatibilité |
| **sing-box** (SagerNet) | Hysteria, Hysteria2, TUIC, Shadowsocks 2022, VLESS/VMess/Trojan (compat), WireGuard, SSH, AnyTLS, ShadowTLS, Naive, Mieru, TrustTunnel | 1.11+ / 1.14+ | Binaire unique, JSON propre, NATIF pour Hysteria2/TUIC/WireGuard (absents de Xray) |
| **OpenSSH + Dropbear** | SSH direct, SSH-WS, SSH-TLS (stunnel), SSH Payload | OpenSSH 8.9+, Dropbear 2022.85+ | SSH n'est pas un proxy Xray/sing-box : tunnel TCP chiffré E2E, relay WS→TCP aveugle |
| **Compléments** | OpenVPN, UDP-Custom, SlowDNS (dnstt), ZiVPN, BadVPN UDPGW | — | Moteurs dédiés, pas de simulation |

**Décision :** Xray-core + sing-box + OpenSSH/Dropbear. Aucun protocole du périmètre n'est abandonné faute de moteur — si un moteur ne couvre pas un protocole, un moteur complémentaire est prévu (ex. Hysteria2/TUIC/WireGuard → sing-box).

## 2. Matrice exhaustive

### 2.1 SSH (moteur : OpenSSH / Dropbear)

| Variante | Transport | Sécurité | Port cible | Identifiants | Params spécifiques | Client testé | État |
|---|---|---|---|---|---|---|---|
| SSH Direct | RAW TCP | SSH native | **22** | user + pass (PAM) | — (pas de PATH) | OpenSSH, Termius | Implémenté |
| SSH WebSocket (WS) | WS (HTTP Upgrade) | SSH E2E, WS clair | **80** | user + pass | PATH WS (`/ssh`) | HTTP Custom, NetMod | Implémenté |
| SSH Payload | HTTP Injector / WS | SSH E2E | **80** | user + pass | Payload (Host, Upgrade) | HTTP Custom | Implémenté |
| SSH WebSocket + TLS (WSS) | WS over TLS | TLS 1.2/1.3 + SSH | **443** | user + pass | PATH + SNI (`/ssh`) | HTTP Custom (SSL), NetMod | Implémenté |
| SSH Payload + TLS | TLS + WS | TLS + SSH | **443** | user + pass | PATH + SNI + Payload | HTTP Custom (SSL) | Implémenté |

**Schéma de ports SSH (officiel) :** Direct **22** · Payload **80** · WebSocket + TLS **443**. Les anciens ports exotiques (ex-ports Dropbear/WS historiques) sont supprimés de toute annonce client — Dropbear 8888 et le bridge WS local sont **internes uniquement** (127.0.0.1), servis via nginx `/ssh` sur 80 (clair) et 443 (TLS). `connection_info` renvoie les identifiants et les ports de **chaque variante directement** (port_direct 22, port_payload 80, port_ws_tls 443, ws_path `/ssh`).

**Architecture SSH :** client → (TLS 443 optionnel) → nginx `/ssh` → WS Upgrade → relay WS→TCP (aveugle, ne voit que du chiffré) → Dropbear/sshd. Le relay ne déchiffre jamais SSH. Payload = en-tête HTTP injecté par l'app (Host/SNI) avant le WS sur port 80.

### 2.2 Xray-core (moteur : Xray-core)

| Protocole | Transports compatibles | Sécurités | PATH ? | Identifiants | Notes |
|---|---|---|---|---|---|
| **VLESS** | RAW, XHTTP, gRPC, WS, HTTPUpgrade, mKCP | TLS, REALITY, Vision (RAW+TLS/REALITY), Encryption optionnelle | Oui (WS/HTTPUpgrade/gRPC/XHTTP) | UUID | Principal, stateless, pas de dépendance horloge |
| **VMess** | RAW, XHTTP, gRPC, WS, HTTPUpgrade, mKCP | TLS, REALITY | Oui (WS/gRPC/XHTTP) | UUID + alterId, horloge ±120s | Legacy, déprécié v26 mais supporté |
| **Trojan** | RAW, XHTTP, gRPC, WS, HTTPUpgrade, mKCP | TLS/REALITY **requis** | Oui (WS/gRPC/XHTTP) | Password (SHA224) | Mimétisme HTTPS, fallback |
| **SOCKS** | RAW (limité pour UDP) | none/TLS/REALITY (limité) | Non | user/pass (SOCKS5) | Proxy applicatif standard |
| **Shadowsocks** | RAW (limité UDP) | AEAD (payload) | Non | method + password | Classic + 2022 |
| **Hysteria (v1)** | Hysteria (QUIC) | TLS **requis** | Non | auth | Via Xray QUIC ou sing-box |
| **MASQUE** | MASQUE (HTTP/3) | TLS **requis** | Non | auth | Via Xray v26 / sing-box |

**Transports Xray :** RAW (TCP direct), XHTTP (SplitHTTP, recommandé, CDN+REALITY), gRPC (HTTP/2, serviceName), WS (HTTP Upgrade, CDN), HTTPUpgrade, mKCP (UDP fiable). REALITY uniquement avec RAW/XHTTP/gRPC. Vision uniquement RAW+TLS/REALITY (sans Encryption).

### 2.3 sing-box (moteur : sing-box)

| Protocole | Transport | Sécurité | PATH ? | Identifiants | Notes |
|---|---|---|---|---|---|
| **Hysteria** | QUIC | TLS intégré | Non | auth, Brutal CC | Réseaux perteux |
| **Hysteria2** | QUIC | TLS intégré | Non | password, port hopping, obfs | Amélioré, natif sing-box |
| **TUIC v5** | QUIC | TLS 1.3 intégré | Non | UUID + password | Multiplex natif QUIC, 0-RTT |
| **Shadowsocks 2022** | TCP/UDP | AEAD | Non | method + base64 key | 2022-blake3 |
| **WireGuard** | UDP natif | Cryptokey | Non | private/public key, IP | Full VPN, endpoint |
| **SSH** | TCP | SSH native | Non (ou WS via transport) | user/pass | Client+serveur |
| **AnyTLS** | TCP | TLS | Non | password | Anti-censure |
| **ShadowTLS** | TCP | TLS | Non | password | v1/v2/v3 |
| **Naive** | HTTP/2 | TLS | Non | user/pass | Mimétisme navigateur |
| **Mieru** | TCP/UDP | — | Non | user/pass | Censorship-resistant |
| **TrustTunnel** | QUIC/TCP | TLS | Non | — | — |
| **VLESS/VMess/Trojan** | V2Ray transports (HTTP, WS, gRPC, QUIC, HTTPUpgrade) | TLS/REALITY | Oui (WS/gRPC) | UUID/password | Compat Xray, pas de XHTTP/mKCP |
| **OpenVPN** | TCP/UDP | TLS | Non | cert | Endpoint sing-box |

### 2.4 Autres moteurs

| Protocole | Moteur | Transport | Notes |
|---|---|---|---|
| OpenVPN | OpenVPN | TCP/UDP + TLS | TCP 1194, UDP 2200, SSL |
| UDP-Custom | udp-custom | UDP | 1-65535, BadVPN UDPGW 7100-7300 |
| SlowDNS / dnstt | dnstt | DNS | NS domain, ALL ports |
| ZiVPN | ZiVPN | UDP | 5667 |
| Squid | Squid | HTTP proxy | 3128/8080 |
| OHP | OHP | TCP | 8000 |

## 3. Règles d'implémentation (non négociables)

1. **Formulaires par protocole :** chaque protocole n'affiche que ses paramètres (ex. VLESS+WS → UUID, PATH, TLS/REALITY ; Hysteria2 → password, port hopping, obfs, pas de PATH ; SSH → user/pass, PATH seulement si WS).
2. **Génération :** UUID (VLESS/VMess/TUIC), password SHA224 (Trojan), base64 key (SS2022), keypair (WireGuard), user/pass PAM (SSH). Jamais de régénération à la consultation.
3. **Configs :** serveur (Xray/sing-box JSON validé par `xray test` / `sing-box check`) + client (URI `vless://`, `vmess://`, `trojan://`, `hysteria2://`, `tuic://`, `wg://`, SSH payload) importable dans v2rayNG, Streisand, Hiddify, NekoBox, OpenVPN Connect, HTTP Custom.
4. **Ports/services :** détection de conflit avant écoute, jamais de modification silencieuse. 443 partagé via nginx reverse proxy (SNI/ALPN/path), 80 pour ACME/NTLS.
5. **Comptes :** quotas (octets entiers), expiry UTC, suspension (désactive l'inbound, conserve les données), trafic réel via StatsService / sing-box stats.
6. **Tests :** connexion réelle avec client compatible pour chaque protocole/variante, pas seulement génération JSON. Matrice de test : protocole × moteur × version × port × client.
7. **Limites documentées :** VMess déprécié (Xray v26), gRPC/WS warning (XHTTP recommandé), sing-box sans XHTTP/mKCP, Xray sans Hysteria2/TUIC natif → sing-box. Aucune suppression silencieuse du périmètre.

## 4. État d'implémentation (2026-12-25, honnête)

| Bloc | État réel |
|---|---|
| **SSH** (Direct 22, Payload 80, WS+TLS 443) | **Implémenté et testé** : Dropbear interne + bridge ws-dropbear + nginx `/ssh` sur 80 et 443 câblés par l'installateur (jalon m6b) ; identifiants + ports retournés directement par l'API ; provisioning système réel (`useradd`/`chpasswd`/`usermod`/`userdel`) prouvé par tests |
| **VLESS / VMess / Trojan / Shadowsocks (WS + gRPC)** | **Moteur câblé** : service Xray (binaire local, JSON valide, inbounds 127.0.0.1) + routage nginx `/vless /vmess /trws /ssws` (+ gRPC) sur 443 ; identifiants/UUID générés par l'API. **Reste à faire** : ajout dynamique des comptes clients dans la config Xray (documenté en limitation README) |
| **Hysteria2 / TUIC / WireGuard / AnyTLS / ShadowTLS / Naive / Mieru** | **Moteur sing-box installé** (binaire local) mais **pas encore de provisioning de comptes** — non déclaré fonctionnel |
| **OpenVPN / UDP-Custom / SlowDNS / ZiVPN / Squid / OHP** | Scripts v1 conservés (ports documentés) ; **non re-testés de bout en bout** par le nouvel installateur — non déclaré fonctionnel sans preuve |

Aucun protocole n'est déclaré « Testé » sans connexion réelle depuis un client. La matrice ci-dessus est la référence : chaque ligne ne passe à « Testé » qu'avec preuve (client, version, port, résultat). Le provisioning SSH, lui, est complet et prouvé par tests automatisés (44 pytest + 17 E2E).
