"""Encryption at rest for agent gateway keys."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet


def _fernet(secret: str) -> Fernet:
    if not secret:
        raise RuntimeError("LOOM_ENCRYPTION_KEY is not set")
    # Any secret string works: derive a valid 32-byte Fernet key from it.
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))


def encrypt(secret: str, value: str) -> str:
    return _fernet(secret).encrypt(value.encode()).decode()


def decrypt(secret: str, value: str) -> str:
    return _fernet(secret).decrypt(value.encode()).decode()
