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
