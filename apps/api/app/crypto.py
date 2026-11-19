"""Fernet encryption derived from VAULT_MASTER_KEY (sha256 of the hex secret)."""
import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from .config import get_settings


def _fernet() -> Fernet:
    key = get_settings().vault_master_key
    if not key:
        # Dev fallback so the app boots without a key; secrets still encrypted at rest.
        key = "dev-only-master-key-do-not-use-in-prod"
    digest = hashlib.sha256(key.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return ""
