"""Création et validation des jetons d'accès JWT."""

from __future__ import annotations

import time
from typing import Any

import jwt

from backend.app.core.config import get_settings

_ALLOWED_ALGORITHM = "HS256"
_ALLOWED_ROLES = {"client", "agent_pdv", "admin"}


def _jwt_settings() -> tuple[str, int]:
    settings = get_settings()
    secret = settings.jwt_secret_key
    if (
        not secret
        or len(secret) < 32
        or secret.startswith("CHANGE_ME")
        or settings.jwt_algorithm != _ALLOWED_ALGORITHM
    ):
        raise RuntimeError(
            "Configurez une JWT_SECRET_KEY aléatoire d'au moins 32 caractères et JWT_ALGORITHM=HS256."
        )
    return secret, settings.jwt_access_token_expire_minutes


def validate_jwt_configuration() -> None:
    """Échoue au démarrage si la clé JWT ou l'algorithme ne sont pas sûrs."""
    _jwt_settings()


def create_access_token(user_id: int, role: str) -> tuple[str, int]:
    """Crée un JWT court ne contenant que l'identifiant, le rôle et ses dates."""
    if role not in _ALLOWED_ROLES:
        raise ValueError("Rôle utilisateur inconnu.")
    secret, expires_minutes = _jwt_settings()
    issued_at = int(time.time())
    expires_at = issued_at + expires_minutes * 60
    token = jwt.encode(
        {"sub": str(user_id), "role": role, "iat": issued_at, "exp": expires_at},
        secret,
        algorithm=_ALLOWED_ALGORITHM,
    )
    return token, expires_minutes * 60


def decode_access_token(token: str) -> dict[str, Any]:
    """Valide la signature HS256 et exige les claims minimaux de l'application."""
    secret, _ = _jwt_settings()
    claims = jwt.decode(
        token,
        secret,
        algorithms=[_ALLOWED_ALGORITHM],
        options={"require": ["sub", "role", "iat", "exp"]},
    )
    if claims.get("role") not in _ALLOWED_ROLES:
        raise jwt.InvalidTokenError("Rôle JWT invalide.")
    return claims
