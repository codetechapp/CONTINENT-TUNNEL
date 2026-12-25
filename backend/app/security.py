"""Secrets: VPN credentials encrypted at rest (Fernet, key from env).
Panel passwords are NEVER stored in a recoverable form (bcrypt one-way only).
Consultation of VPN credentials requires permission + is audit-logged."""
import os
import base64
from cryptography.fernet import Fernet, InvalidToken

def _key() -> bytes:
    k = os.environ.get("CT_SECRET_KEY", "")
    if not k:
        # Derive stable dev key; installer generates a real one via openssl
        k = "dev-only-key-change-me-0123456789abcdef"
    raw = k.encode()[:32]
    return base64.urlsafe_b64encode(raw.ljust(32, b"0"))

_fernet = None
def _f() -> Fernet:
    global _fernet
    if _fernet is None:
        _fernet = Fernet(_key())
    return _fernet

def encrypt(plain: str) -> str:
    return _f().encrypt(plain.encode()).decode()

def decrypt(token: str) -> str:
    try:
        return _f().decrypt(token.encode()).decode()
    except (InvalidToken, Exception):
        raise ValueError("Cannot decrypt credential (key mismatch)")
