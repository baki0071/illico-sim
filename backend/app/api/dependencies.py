"""Dépendances HTTP pour authentification, utilisateur courant et RBAC."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import InvalidTokenError

from backend.app.core.tokens import decode_access_token
from backend.app.db.database import db_session
from backend.app.services.auth import record_locked_pin_attempt

_bearer_scheme = HTTPBearer(auto_error=False)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise",
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
) -> dict[str, Any]:
    """Vérifie le JWT puis revalide le statut et le rôle de l'utilisateur en base."""
    if credentials is None:
        raise _unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
        user_id = int(claims["sub"])
        if user_id <= 0:
            raise ValueError("Identifiant invalide.")
    except (InvalidTokenError, KeyError, TypeError, ValueError, RuntimeError):
        raise _unauthorized() from None

    with db_session(request.app.state.db_path) as conn:
        row = conn.execute(
            """
            SELECT id, username, role, is_active, locked_until
            FROM users WHERE id = ?;
            """,
            (user_id,),
        ).fetchone()
    if row is None or not row["is_active"] or row["role"] != claims["role"]:
        raise _unauthorized()

    if row["locked_until"] is not None:
        locked_until = datetime.fromisoformat(row["locked_until"].replace("Z", "+00:00"))
        if locked_until > datetime.now(timezone.utc):
            if request.url.path == "/auth/verify-pin":
                ip_address = (
                    request.client.host if request.client is not None else None
                )
                record_locked_pin_attempt(
                    request.app.state.db_path,
                    user_id,
                    ip_address,
                    request.headers.get("user-agent"),
                )
            raise _unauthorized()
    return {"id": int(row["id"]), "username": row["username"], "role": row["role"]}


def require_roles(*roles: str) -> Callable[..., dict[str, Any]]:
    """Construit une dépendance RBAC réutilisable pour les futures routes métier."""
    allowed = frozenset(roles)
    if not allowed or not allowed <= {"client", "agent_pdv", "admin"}:
        raise ValueError("Au moins un rôle Illico-Sim valide est requis.")

    def role_guard(
        current_user: dict[str, Any] = Depends(get_current_user),
    ) -> dict[str, Any]:
        if current_user["role"] not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Accès refusé",
            )
        return current_user

    return role_guard
