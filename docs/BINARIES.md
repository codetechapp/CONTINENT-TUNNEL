# Binaires externes — liste exacte

Ces fichiers sont **indispensables** au fonctionnement des protocoles. Ils ne sont pas inclus dans le dépôt (trop lourds) mais se téléchargent en **une seule commande** :

```bash
bash tools/fetch-bundles.sh
git add module/bin && git commit -m "bundles" && git push
```

## Fichiers requis

| # | Nom exact du fichier | Version | Source officielle | Utilité | Dossier cible | Nom dans le dépôt |
|---|---|---|---|---|---|---|
| 1 | `Xray-linux-64.zip` | dernière stable (via GitHub API `XTLS/Xray-core`) | `https://github.com/XTLS/Xray-core/releases/latest` → asset `Xray-linux-64.zip` | Moteur VLESS, VMess, Trojan, SOCKS, Shadowsocks, Hysteria, MASQUE, transports XHTTP/gRPC/WS/RAW/mKCP | `module/bin/` | `module/bin/Xray-linux-64.zip` |
| 2 | `sing-box-<ver>-linux-amd64.tar.gz` | dernière stable (via API `SagerNet/sing-box`) | `https://github.com/SagerNet/sing-box/releases/latest` → asset `sing-box-<ver>-linux-amd64.tar.gz` | Moteur Hysteria2, TUIC, WireGuard, AnyTLS, ShadowTLS, Naive, Mieru, SS2022 | `module/bin/` | `module/bin/sing-box.tar.gz` |
| 3 | `SHA256SUMS` | généré | — | Vérification d'intégrité (l'installateur refuse en cas de mismatch) | `module/bin/` | `module/bin/SHA256SUMS` |
| 4 | `xray.version` / `sing-box.version` | — | — | Versions pinées (anti-rollback) | `module/bin/` | idem |

## Commande unique (terminal GitHub authentifié)

```bash
bash tools/fetch-bundles.sh
```

Le script interroge l'API GitHub, télécharge les dernières versions stables, écrit les checksums SHA256. Ensuite commit/push — l'installateur VPS ne télécharge **plus jamais** rien pour les protocoles (tout est local + vérifié).

## Déjà présents dans le dépôt (fournis par le projet)

| Fichier | Rôle |
|---|---|
| `module/udp-custom-linux-amd64` | Moteur UDP-Custom |
| `module/newudpgw` | Serveur UDP gateway |
| `module/ws-stunnel` / `ws-stunnel.service` | SSH over WS via stunnel |
| `module/dropbear-ws.py` | Dropbear WebSocket |
| `module/openvpn-wss.py` | OpenVPN over WS |
| `module/proxy3.js` | Proxy OHP |
| `module/config.json`, `xray_config_full.json`, `udp_config.json` | Configs de base (générées/étendues à l'install) |
