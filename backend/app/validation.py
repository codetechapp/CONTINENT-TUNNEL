"""Server-side validation — no user input may crash the app or corrupt data."""
import re
from datetime import datetime, date

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-+@]{3,128}$")
SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9 _.@\-]{1,128}$")
DOMAIN_RE = re.compile(r"^(?!-)[A-Za-z0-9-]{1,63}(?<!-)(\.(?!-)[A-Za-z0-9-]{1,63}(?<!-))+$")

class ValidationError(ValueError):
    pass

def check_username(v: str) -> str:
    if not v or not USERNAME_RE.match(v):
        raise ValidationError("Username invalid (3-128 chars: letters, digits, ._-+@)")
    if "@" not in v:
        raise ValidationError("Username must contain @")
    return v

# VPN client usernames (the VPN credential itself, NOT a panel account):
# plain identifiers like the original script — no @ required.
VPN_USERNAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-@]{2,127}$")
# SSH usernames become REAL system users — Ubuntu useradd NAME_REGEX compatible.
SYSTEM_USERNAME_RE = re.compile(r"^[a-z][a-z0-9_.\-]{2,31}$")

def check_vpn_username(v: str, system: bool = False) -> str:
    """VPN client identifier. system=True → must be a valid Linux username (SSH)."""
    if not v:
        raise ValidationError("Username is required")
    if system:
        if not SYSTEM_USERNAME_RE.match(v):
            raise ValidationError("SSH username: 3-32 chars, lowercase letters/digits/._- and must start with a letter (Linux system user)")
        return v
    if not VPN_USERNAME_RE.match(v):
        raise ValidationError("Username: 3-128 chars (letters, digits, ._-@), must start with a letter or digit")
    return v

def check_ssh_password(v: str) -> str:
    """SSH password travels through chpasswd ('user:pass' lines) — no ':' or newlines."""
    if not v or len(v) < 4 or len(v) > 64:
        raise ValidationError("Password must be 4-64 characters")
    if any(c in v for c in ":\n\r "):
        raise ValidationError("Password must not contain spaces, ':' or line breaks")
    return v

def check_password(v: str) -> str:
    if not v or len(v) < 6 or len(v) > 256:
        raise ValidationError("Password must be 6-256 characters")
    return v

def check_name(v: str, field: str = "name") -> str:
    if not v or not SAFE_NAME_RE.match(v):
        raise ValidationError(f"{field} invalid (1-128 chars: letters, digits, spaces, ._-+@)")
    return v

def check_days(days: int, max_days: int = 3650) -> int:
    if not isinstance(days, int) or days < 1 or days > max_days:
        raise ValidationError(f"Duration must be 1-{max_days} days")
    return days

def check_date(v: str | None) -> date | None:
    if v in (None, ""):
        return None
    try:
        d = datetime.strptime(str(v)[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ValidationError("Date must be YYYY-MM-DD")
    if d.year < 2000 or d.year > 2100:
        raise ValidationError("Date out of range")
    return d

def check_port(p) -> int:
    try:
        p = int(p)
    except (TypeError, ValueError):
        raise ValidationError("Port must be an integer")
    if p < 1 or p > 65535:
        raise ValidationError("Port must be 1-65535")
    return p

def check_ports(s: str) -> str:
    if not s:
        return ""
    for part in str(s).replace(" ", "").split(","):
        if part:
            check_port(part)
    if len(s) > 256:
        raise ValidationError("Ports field too long")
    return s

def check_domain(v: str) -> str:
    if not v or len(v) > 253 or not DOMAIN_RE.match(v):
        raise ValidationError("Invalid domain name")
    return v.lower()

def check_path(v: str | None) -> str | None:
    """One free-form PATH per configuration (owner rule 2026-12-26): the admin
    may type ANY custom value ("/", "/vpn", "/ws", ...) or leave it empty.
    The only hard constraints are technical: an HTTP path starts with '/', is
    <= 255 chars and contains no whitespace/control characters."""
    if v in (None, ""):
        return None
    v = str(v).strip()
    if not v:
        return None
    if len(v) > 255 or not v.startswith("/") or any(c.isspace() or ord(c) < 32 for c in v):
        raise ValidationError("PATH must start with / and contain no spaces or control characters "
                              "(e.g. /, /vpn, /ws — or leave it empty)")
    return v

def check_gb(v) -> int | None:
    if v in (None, ""):
        return None
    try:
        g = int(v)
    except (TypeError, ValueError):
        raise ValidationError("Quota must be an integer (GB)")
    if g < 0 or g > 1_000_000:
        raise ValidationError("Quota must be 0-1000000 GB")
    return g
