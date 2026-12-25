#!/usr/bin/env python3
"""Wire protocol locations into the panel's nginx server blocks.

Usage: nginx_wire.py <site-file> <domain>

Ensures every `server { ... }` block in the given nginx site file that serves
<domain> (both the :80 block and the :443 ssl block certbot produces) contains
the protocol locations, without touching the panel's own `location /`:

  /ssh         -> 127.0.0.1:8880  (SSH Payload on 80, SSH WS+TLS on 443)
  /vless       -> 127.0.0.1:14016   /vless-grpc   -> 127.0.0.1:24456
  /vmess       -> 127.0.0.1:23456   /vmess-grpc   -> 127.0.0.1:31234
  /trws        -> 127.0.0.1:25432   /trojan-grpc  -> 127.0.0.1:33456
  /ssws        -> 127.0.0.1:30300   /ss-grpc      -> 127.0.0.1:30310

Also guarantees the `map $http_upgrade $connection_upgrade` used by the
WebSocket proxy headers exists exactly once in the file (certbot never adds it).
Idempotent: running twice changes nothing. Exit 0 = wired, 1 = error.
"""
import re
import sys

WS_LOCATIONS = {  # path -> internal port (WebSocket upgrade required)
    "/ssh": 8880,
    "/vless": 14016,
    "/vmess": 23456,
    "/trws": 25432,
    "/ssws": 30300,
}
GRPC_LOCATIONS = {  # path -> internal port (gRPC)
    "/vless-grpc": 24456,
    "/vmess-grpc": 31234,
    "/trojan-grpc": 33456,
    "/ss-grpc": 30310,
}

MAP_BLOCK = """map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}
"""


def ws_location(path: str, port: int) -> str:
    return f"""    location {path} {{
        if ($http_upgrade != "websocket") {{ return 404; }}
        proxy_redirect off;
        proxy_pass http://127.0.0.1:{port};
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    }}
"""


def grpc_location(path: str, port: int) -> str:
    return f"""    location {path} {{
        grpc_pass grpc://127.0.0.1:{port};
    }}
"""


def server_blocks(text: str):
    """Yield (start, end) index pairs of top-level `server { ... }` blocks."""
    for m in re.finditer(r"^server\s*\{", text, re.M):
        depth, i = 0, m.start()
        while i < len(text):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    yield m.start(), i + 1
                    break
            i += 1


def wire(text: str, domain: str) -> str:
    out = text
    # Walk blocks from the end so earlier indices stay valid while editing.
    blocks = [(s, e) for s, e in server_blocks(out) if domain in out[s:e]]
    if not blocks:
        raise SystemExit(f"no server block for domain {domain} found")
    for start, end in reversed(blocks):
        block = out[start:end]
        # Skip redirect-only blocks (certbot's `return 301 https://...`): nothing to serve there.
        if re.search(r"return\s+30[1278]\b", block) and "proxy_pass" not in block and "location" not in block:
            continue
        additions = []
        for path, port in WS_LOCATIONS.items():
            if f"location {path} " not in block and f"location {path}{{" not in block:
                additions.append(ws_location(path, port))
        for path, port in GRPC_LOCATIONS.items():
            if f"location {path} " not in block and f"location {path}{{" not in block:
                additions.append(grpc_location(path, port))
        if not additions:
            continue
        # Insert before the panel's own `location /` if present, else before closing brace.
        m = re.search(r"^\s*location\s+/\s*\{", block, re.M)
        insert_at = m.start() if m else block.rfind("}")
        block = block[:insert_at] + "".join(additions) + block[insert_at:]
        out = out[:start] + block + out[end:]
    if "map $http_upgrade $connection_upgrade" not in out:
        out = MAP_BLOCK + out
    return out


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    path, domain = sys.argv[1], sys.argv[2]
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print(f"cannot read {path}: {e}")
        return 1
    try:
        new = wire(text, domain)
    except SystemExit as e:
        print(e)
        return 1
    if new != text:
        with open(path, "w", encoding="utf-8") as f:
            f.write(new)
        print(f"wired protocol locations into {path}")
    else:
        print(f"{path} already wired")
    return 0


if __name__ == "__main__":
    sys.exit(main())
