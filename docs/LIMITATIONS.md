# Documented limits — honest, verified, never simulated

Updated 2026-12-25 by real-binary testing (the bundled engines were actually executed).

## Per-user traffic accounting
- **SSH** : per-user accounting is real (iptables owner/UID counters + /proc/<pid>/io) with documented limits (shared processes, reconnects).
- **UDP-Custom** (validated by the owner) : this engine version has **no reliable per-user measurement** (single process, internal auth). The panel shows global kernel counters and enforces the **duration quota** — consumption is never simulated.
- **ZiVPN** (validated by the owner) : same documented limitation — the password is the engine auth key, per-user traffic is not measurable natively; global counters + duration quota only, nothing simulated.
- **VLESS / VMess / Trojan** : real per-user measurement is available through the Xray API (inbound dokodemo-door on 10085, stats keyed by email = username). Collection is wired progressively; until collected, `used_bytes` stays honestly at its last real value.

## Xray engine (bundled v26.12.22 — actually executed during tests)
- The upstream binary prints **deprecation warnings for the WebSocket transport** ("migrate to XHTTP H2 & H3 as soon as possible"). WS still works today and the owner's wired inbounds are used as-is; this is documented, not hidden. VLESS XHTTP (15000) is offered as a wired alternative.
- The `blackhole` outbound in the stock config is also deprecated upstream (migrate to `freedom` + firewall rule). Still functional today.

## VLESS Reality (owner-validated chantier)
- The Reality inbound structure shipped by `installer/xray_reality_setup.py` is **validated by the real xray binary in the test suite**, including real `x25519` key generation.
- Activation moves public :443 from nginx to Xray, with nginx serving HTTPS/WS internally on 127.0.0.1:8443 behind Xray's fallback. Expect a **~1 second switch interruption** during activation; the tool verifies the whole chain (xray active, :443 listening, `https://domain/health` through the fallback) and **restores both configs from backup on any failure**.
- Requires a valid domain + DNS + certificate first. Reality clients = UUID + flow `xtls-rprx-vision`.

## E2E test harness
- `CT_ENGINE_MOCK=1` enables an engine boundary mock **for the E2E smoke test only**, and is doubly locked: it refuses to activate unless the database is **sqlite** (production uses PostgreSQL) and the installer never sets it. On a real VPS nothing is ever simulated.

## Nodes (§6)
- The node registry, per-user node authorization and per-node protocol
  availability are fully implemented and server-enforced.
- **Provisioning on an EXTERNAL node is honestly refused in this build**
  (clear 400 message). It requires a remote agent that does not exist yet —
  registered, authorizable and visible, but never pretended operational.

## Protocol authorization (§5)
- No explicit list = documented legacy full access (accounts created before
  the feature). Saving an explicit list restricts the user server-side in
  EVERY interface (panel, terminal, bot — same API).

## Telegram bot (§11)
- The bot logic is complete (guided creation, actions, per-admin mapping to
  panel accounts, same quotas/anti-duplicates through the backend gateway).
- **The live Telegram round-trip can only be verified on the real VPS** with a
  real bot token and outbound network to api.telegram.org — the panel's
  "Test Telegram API" button performs that real call and reports honestly.
  Automated tests cover the gateway (auth, mapping, quotas, duplicates) with
  a fake token; nothing about the Telegram cloud API is simulated.

## Terminal root access (validated 'root_only')
- root opens the console through a local secret (/etc/ct/local.secret, 0600)
  mapped to the super-admin account, from 127.0.0.1 only. Linux protections
  (PAM, PermitRootLogin, sudo) are never modified. Additional system users
  can be authorized later by the super admin (not in this build).

## Installation reboot (§13)
- The initial installation schedules a REQUIRED reboot (shutdown -r +1,
  cancellable with --no-reboot / CT_NO_REBOOT=1) and the terminal menu
  verifies every service on the first root login after it (real checks).

## Overhaul 2026-12-26 — remaining honest limitations
- **Real external VPN connections were NOT tested from this environment.** The
  diagnosis and fixes are verified on the REAL configuration files (Xray JSON
  inbounds + nginx locations, backups, idempotence) by automated tests, but a
  live connection from an external VPN app must still be validated on the VPS
  (the sandbox has no VPS access and no external network path to it).
- Xray inbounds intentionally stay on **127.0.0.1**: nginx terminates TLS on
  80/443 and proxies to them (installer/nginx_wire.py). Binding them to
  0.0.0.0 would expose internal high ports — it is NOT a fix.
- Custom configuration PATHs are provisioned end-to-end (new Xray inbound on a
  free loopback port + nginx location) for **ws and xhttp**; gRPC keeps the
  wired `<protocol>-grpc` serviceName locations. XHTTP client compatibility
  must be confirmed with a real client on the VPS.
- After a configuration PATH change, **existing clients keep their original
  endpoint** (their inbound and nginx location are untouched); new clients use
  the new PATH. This is deliberate and non-destructive.
- The Telegram **interactive** flows (buttons, access requests notifications)
  need a real bot token on the VPS; the backend gateway for all of them
  (permissions, pagination, access request accept/refuse, account creation,
  attribution) is covered by automated API tests with a fake token.
- Account creation from the bot does not attribute configurations/nodes to the
  new account — do it from the panel (super admin or an authorized reseller).
- UDP Custom / ZiVPN per-user traffic measurement remains an engine limitation
  (global kernel counters only), as previously documented.
