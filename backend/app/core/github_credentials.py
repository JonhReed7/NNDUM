from base64 import urlsafe_b64encode

from cryptography.fernet import Fernet

from app.core.config import settings


def github_cipher() -> Fernet:
    key = bytes.fromhex(settings.GITHUB_TOKEN_KEY)
    if len(key) != 32:
        raise ValueError("GITHUB_TOKEN_KEY must contain 32 bytes encoded as hex")
    return Fernet(urlsafe_b64encode(key))
