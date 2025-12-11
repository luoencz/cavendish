"""Small helpers for encrypting/decrypting secrets (PATs) at rest."""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from cavendish.config import settings


def _fernet() -> Fernet:
    key = getattr(settings, "credentials_key", "")
    if not key:
        raise RuntimeError("CAVENDISH_CREDENTIALS_KEY is required to store git credentials")
    return Fernet(key.encode())


def encrypt_secret(secret: str) -> str:
    """Encrypt a secret string; returns ciphertext as utf-8 string."""
    return _fernet().encrypt(secret.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a ciphertext string; returns plaintext as utf-8 string."""
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except InvalidToken as e:
        raise ValueError("Invalid credentials key or corrupted encrypted secret") from e


