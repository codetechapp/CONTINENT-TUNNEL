"""Duration rules (backend-enforced, never trust frontend).

Owner rule (2026-12-26, applies to the panel, the terminal AND Telegram alike —
no interface may bypass it):
  - creation: MIN 7 days, MAX 30 days, for EVERY role (including super admin);
  - renewal:  MAX 30 days per operation (and, for non-super-admins, only when
    <= 7 days left or expired — the pre-existing window rule is kept).
"""
from datetime import datetime, timezone, timedelta

MIN_CREATE_DAYS = 7
MAX_CREATE_DAYS = 30
RENEWAL_WINDOW_DAYS = 7


def days_left(expires_at: datetime | None) -> int | None:
    if not expires_at:
        return None
    now = datetime.now(timezone.utc)
    exp = expires_at if expires_at.tzinfo else expires_at.replace(tzinfo=timezone.utc)
    return (exp - now).days


def check_create_duration(actor_role: str, days: int) -> tuple[bool, str]:
    """Same 7-30 day rule for every role and every interface (§2.5)."""
    if not isinstance(days, int) or isinstance(days, bool) or days < MIN_CREATE_DAYS:
        return False, f"Minimum creation duration is {MIN_CREATE_DAYS} days"
    if days > MAX_CREATE_DAYS:
        return False, f"Maximum creation duration is {MAX_CREATE_DAYS} days"
    return True, ""


def check_renewal(actor_role: str, expires_at: datetime | None, days: int, is_creator: bool) -> tuple[bool, str]:
    # Max 30 days per renewal operation — no role can bypass it from any UI.
    if not isinstance(days, int) or isinstance(days, bool) or days < 1 or days > MAX_CREATE_DAYS:
        return False, f"Each renewal is limited to {MAX_CREATE_DAYS} days maximum"
    if actor_role == "super_admin":
        return True, ""
    if not is_creator:
        return False, "Only the creator (or super admin) can renew"
    d = days_left(expires_at)
    if d is not None and d > RENEWAL_WINDOW_DAYS:
        return False, f"Renewal only when <= {RENEWAL_WINDOW_DAYS} days left or expired"
    return True, ""
