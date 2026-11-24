import base64
import hashlib
from cryptography.fernet import Fernet, InvalidToken
from .config import get_settings


def _fernet() -> Fernet:
    key = get_settings().vault_master_key.strip()
    if not key:
        # Deterministic dev fallback key derived from a constant (NOT secure for prod, but functional)
        digest = hashlib.sha256(b"basic-instinct-dev-vault-key").digest()
        key = base64.urlsafe_b64encode(digest).decode()
    else:
        # If user provided raw 32-byte-ish secret, normalize to Fernet key form
        try:
            # Accept already-valid Fernet keys
            if len(key) == 44:
                base64.urlsafe_b64decode(key.encode())
            else:
                raise ValueError
        except Exception:
            digest = hashlib.sha256(key.encode("utf-8")).digest()
            key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key.encode("utf-8"))


def encrypt_text(plaintext: str) -> str:
    if plaintext is None:
        plaintext = ""
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_text(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken:
        return ""
