"""License verification via GitHub runway.json (owner-managed, no private API)."""
import httpx
from ..config import get_settings

def verify_license(key: str, vps_ip: str) -> tuple[bool, str, dict | None]:
    """Returns (ok, reason, entry). Checks format, online validation, IP, expiry."""
    parts = key.strip().split("-")
    if len(parts) != 5 or any(len(p) != 5 for p in parts):
        return False, "Invalid key format (expected XXXXX-XXXXX-XXXXX-XXXXX-XXXXX)", None
    settings = get_settings()
    try:
        r = httpx.get(settings.runway_url, timeout=10)
        r.raise_for_status()
        data = r.json()
    except Exception as e:
        return False, f"License server unreachable (grace period applies): {e}", None
    for entry in data:
        if entry.get("key") == key:
            if vps_ip not in entry.get("ips", []):
                return False, "VPS IP not authorized for this key", entry
            if entry.get("expires", "9999-12-31") < __import__("datetime").date.today().isoformat():
                return False, "License expired", entry
            return True, "Valid", entry
    return False, "Unknown key", None
