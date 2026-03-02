"""Shared cryptographic utilities."""

from __future__ import annotations

import os

from cryptography.fernet import Fernet


def get_fernet(key_env: str = "PII_FERNET_KEY") -> Fernet:
    """Get Fernet cipher from environment variable."""
    key = os.getenv(key_env)
    if not key:
        raise ValueError(
            f"Environment variable '{key_env}' is missing. "
            f"Generate one with: uv run python -c \"from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())\""
        )
    return Fernet(key.encode("utf-8"))
