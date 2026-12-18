"""Gestion des connexions SQLite (foreign_keys=ON, journal_mode=WAL) et initialisation."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from backend.app.core.config import DEFAULT_SCHEMA_PATH, get_settings


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Ouvre une connexion SQLite avec intégrité référentielle et sécurité renforcée."""
    target = Path(db_path) if db_path is not None else get_settings().db_path
    target.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(str(target), isolation_level=None, timeout=5.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA trusted_schema = OFF;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


@contextmanager
def db_session(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Fournit une connexion SQLite fermée proprement en fin de bloc."""
    conn = get_connection(db_path)
    try:
        yield conn
    except Exception:
        if conn.in_transaction:
            conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None, schema_path: Path | None = None) -> Path:
    """Initialise la base SQLite à partir du schéma de référence docs/schema.sql."""
    resolved_db = Path(db_path) if db_path is not None else get_settings().db_path
    resolved_schema = schema_path or DEFAULT_SCHEMA_PATH
    if not resolved_schema.is_file():
        raise FileNotFoundError(f"Schéma SQL introuvable : {resolved_schema}")

    schema_sql = resolved_schema.read_text(encoding="utf-8")
    with db_session(resolved_db) as conn:
        conn.executescript(schema_sql)
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA trusted_schema = OFF;")
        conn.execute("PRAGMA journal_mode = WAL;")

    return resolved_db
