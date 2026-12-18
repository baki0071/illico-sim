"""Fonctions de hachage Argon2id explicite pour mots de passe et codes PIN."""

from __future__ import annotations

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

MAX_SECRET_LENGTH = 256

_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)


def hash_secret(plain_value: str) -> str:
    """Hache un mot de passe ou un PIN avec Argon2id."""
    if not plain_value or not plain_value.strip():
        raise ValueError("La valeur à hacher ne peut pas être vide.")
    if len(plain_value) > MAX_SECRET_LENGTH:
        raise ValueError("La valeur dépasse la longueur maximale autorisée.")
    return _PASSWORD_HASHER.hash(plain_value)


def verify_secret(hashed_value: str, plain_value: str) -> bool:
    """Vérifie un mot de passe ou un PIN face à son empreinte Argon2id."""
    if not hashed_value or not plain_value or not plain_value.strip():
        return False
    if len(plain_value) > MAX_SECRET_LENGTH:
        return False
    try:
        return _PASSWORD_HASHER.verify(hashed_value, plain_value)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False
