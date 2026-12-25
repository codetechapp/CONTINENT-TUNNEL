# CONTINENT TUNNEL — Préparation à l'obfuscation

Le code est livré **lisible et non obfusqué**. L'obfuscation sera faite par le propriétaire après livraison.

## Parties obfusquables séparément

- Backend Python (`backend/`) — cœur métier, licences, RBAC.
- Bot Telegram (`bot/`) — logique d'accès.
- Scripts Bash critiques (`installer/`, `core/`) — licence, MAJ.

## Précautions

- Ne pas obfusquer les fichiers de configuration (`*.json`, `*.conf`, `*.service`) ni les migrations.
- Éviter imports dynamiques, `eval`, `exec` sur données externes.
- Garder stables les noms de services systemd, de commandes terminal (2 alias) et de variables de configuration centrale.
- Tester après obfuscation : installation neuve, reprise, licence, MAJ, rollback.
- Conserver une copie source lisible hors VPS.
