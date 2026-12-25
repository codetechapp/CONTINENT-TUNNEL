"""Duration rules (backend-enforced, never trust frontend)."""
from datetime import datetime, timezone, timedelta

MAX_DAYS_LIMITED = 30
RENEWAL_WINDOW_DAYS = 7

def days_left(expires_at: datetime | None) -> int | None:
    if not expires_at:
        return None
    now = datetime.now(timezone.utc)
    exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    return (exp - now).days

def check_create_duration(actor_role: str, days: int) -> tuple[bool, str]:
    if actor_role == "super_admin":
        return True, ""
    if days < 1:
        return False, "Duration must be >= 1 day"
    if days > MAX_DAYS_LIMITED:
        return False, f"Max {MAX_DAYS_LIMITED} days for non-super-admin"
    return True, ""

def check_renewal(actor_role: str, expires_at: datetime | None, days: int, is_creator: bool) -> tuple[bool, str]:
    if actor_role == "super_admin":
        return True, ""
    if not is_creator:
        return False, "Only the creator (or super admin) can renew"
    d = days_left(expires_at)
    if d is not None and d > RENEWAL_WINDOW_DAYS:
        return False, f"Renewal only when <= {RENEWAL_WINDOW_DAYS} days left or expired"
    if days < 1 or days > MAX_DAYS_LIMITED:
        return False, f"Each renewal max {MAX_DAYS_LIMITED} days"
    return True, ""
