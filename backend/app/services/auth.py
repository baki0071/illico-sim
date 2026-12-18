"""Authentification, verrouillage des comptes et traces d'audit."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from backend.app.core.config import get_settings
from backend.app.core.security import hash_secret, verify_secret
from backend.app.db.database import db_session

_DUMMY_PASSWORD_HASH = hash_secret("illico-sim-invalid-user-timing")


class AuthenticationFailed(Exception):
    """Échec d'identifiants ou compte temporairement verrouillé."""


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _timestamp(value: datetime) -> str:
    return value.isoformat(timespec="seconds").replace("+00:00", "Z")


def _is_locked(locked_until: str | None, now: datetime) -> bool:
    if locked_until is None:
        return False
    parsed = datetime.fromisoformat(locked_until.replace("Z", "+00:00"))
    return parsed > now


def _record_login_event(
    conn: sqlite3.Connection,
    user_id: int | None,
    identifier: str,
    event_type: str,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    conn.execute(
        """
        INSERT INTO login_events (
            user_id, identifier_attempted, event_type, ip_address, user_agent
        ) VALUES (?, ?, ?, ?, ?);
        """,
        (user_id, identifier[:64], event_type, ip_address, user_agent[:512] if user_agent else None),
    )


def _record_audit(conn: sqlite3.Connection, user_id: int, action: str) -> None:
    conn.execute(
        """
        INSERT INTO audit_log (actor_user_id, action, target_type, target_id, details_json)
        VALUES (?, ?, 'user', ?, ?);
        """,
        (user_id, action, user_id, json.dumps({"source": "api"})),
    )


def record_locked_pin_attempt(
    db_path: Path | str | None,
    user_id: int,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    """Journalise un essai PIN refusé parce que le compte est verrouillé."""
    now = _utc_now()
    with db_session(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                "SELECT username, locked_until FROM users WHERE id = ?;",
                (user_id,),
            ).fetchone()
            if row is not None and _is_locked(row["locked_until"], now):
                _record_login_event(
                    conn,
                    user_id,
                    row["username"],
                    "account_locked",
                    ip_address,
                    user_agent,
                )
                _record_audit(conn, user_id, "auth.pin.locked")
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise


def authenticate(
    db_path: Path | str | None,
    username: str,
    password: str,
    ip_address: str | None,
    user_agent: str | None,
) -> dict[str, Any]:
    """Vérifie le mot de passe, applique le verrouillage et journalise le résultat."""
    identifier = username.strip().lower()
    settings = get_settings()
    now = _utc_now()
    failed = False

    with db_session(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                """
                SELECT id, username, role, password_hash, failed_login_attempts,
                       locked_until, is_active
                FROM users
                WHERE username = ? COLLATE NOCASE;
                """,
                (identifier,),
            ).fetchone()
            user_id = int(row["id"]) if row else None
            currently_locked = bool(row and _is_locked(row["locked_until"], now))
            stored_hash = row["password_hash"] if row else _DUMMY_PASSWORD_HASH
            password_matches = verify_secret(stored_hash, password)

            if currently_locked:
                _record_login_event(
                    conn, user_id, identifier, "login_failed", ip_address, user_agent
                )
                _record_login_event(
                    conn, user_id, identifier, "account_locked", ip_address, user_agent
                )
                if user_id is not None:
                    _record_audit(conn, user_id, "auth.login.locked")
                failed = True
            elif row is None or not row["is_active"] or not password_matches:
                if row is not None:
                    prior_attempts = (
                        0 if row["locked_until"] is not None else int(row["failed_login_attempts"])
                    )
                    attempts = prior_attempts + 1
                    lock_until = (
                        _timestamp(now + timedelta(minutes=settings.lockout_minutes))
                        if attempts >= settings.lockout_max_attempts
                        else None
                    )
                    conn.execute(
                        """
                        UPDATE users
                        SET failed_login_attempts = ?, locked_until = ?,
                            updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                        WHERE id = ?;
                        """,
                        (attempts, lock_until, user_id),
                    )
                _record_login_event(
                    conn, user_id, identifier, "login_failed", ip_address, user_agent
                )
                if user_id is not None:
                    _record_audit(conn, user_id, "auth.login.failed")
                    if lock_until is not None:
                        _record_login_event(
                            conn,
                            user_id,
                            identifier,
                            "account_locked",
                            ip_address,
                            user_agent,
                        )
                failed = True
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET failed_login_attempts = 0, locked_until = NULL,
                        updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE id = ?;
                    """,
                    (user_id,),
                )
                _record_login_event(
                    conn, user_id, identifier, "login_success", ip_address, user_agent
                )
                _record_audit(conn, user_id, "auth.login.success")
                authenticated_user = {
                    "id": user_id,
                    "username": row["username"],
                    "role": row["role"],
                }
            conn.execute("COMMIT;")
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise

    if failed:
        raise AuthenticationFailed
    return authenticated_user


def verify_user_pin(
    db_path: Path | str | None,
    user_id: int,
    pin: str,
    ip_address: str | None,
    user_agent: str | None,
) -> None:
    """Vérifie le PIN de l'utilisateur courant et verrouille après les échecs répétés."""
    settings = get_settings()
    now = _utc_now()
    failed = False

    with db_session(db_path) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            row = conn.execute(
                """
                SELECT id, username, pin_hash, failed_pin_attempts, locked_until, is_active
                FROM users WHERE id = ?;
                """,
                (user_id,),
            ).fetchone()
            if row is None:
                conn.execute("COMMIT;")
                raise AuthenticationFailed
            pin_account_locked = _is_locked(row["locked_until"], now)
            if not row["is_active"] or pin_account_locked:
                event_type = "account_locked" if pin_account_locked else "pin_failed"
                _record_login_event(
                    conn, user_id, row["username"], event_type, ip_address, user_agent
                )
                _record_audit(
                    conn,
                    user_id,
                    "auth.pin.locked" if pin_account_locked else "auth.pin.failed",
                )
                conn.execute("COMMIT;")
                raise AuthenticationFailed

            if not verify_secret(row["pin_hash"], pin):
                prior_attempts = (
                    0 if row["locked_until"] is not None else int(row["failed_pin_attempts"])
                )
                attempts = prior_attempts + 1
                lock_until = (
                    _timestamp(now + timedelta(minutes=settings.lockout_minutes))
                    if attempts >= settings.lockout_max_attempts
                    else None
                )
                conn.execute(
                    """
                    UPDATE users
                    SET failed_pin_attempts = ?, locked_until = ?,
                        updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE id = ?;
                    """,
                    (attempts, lock_until, user_id),
                )
                _record_login_event(
                    conn, user_id, row["username"], "pin_failed", ip_address, user_agent
                )
                _record_audit(conn, user_id, "auth.pin.failed")
                if lock_until is not None:
                    _record_login_event(
                        conn,
                        user_id,
                        row["username"],
                        "account_locked",
                        ip_address,
                        user_agent,
                    )
                failed = True
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET failed_pin_attempts = 0,
                        updated_at = strftime('%Y-%m-%dT%H:%M:%fZ', 'now')
                    WHERE id = ?;
                    """,
                    (user_id,),
                )
                _record_login_event(
                    conn, user_id, row["username"], "pin_success", ip_address, user_agent
                )
                _record_audit(conn, user_id, "auth.pin.success")
            conn.execute("COMMIT;")
        except AuthenticationFailed:
            raise
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise

    if failed:
        raise AuthenticationFailed
