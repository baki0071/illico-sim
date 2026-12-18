"""Chargement sécurisé de la configuration depuis l'environnement."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SCHEMA_PATH = PROJECT_ROOT / "docs" / "schema.sql"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "illico_sim.db"
_ENV_KEY_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _strip_matching_quotes(value: str) -> str:
    """Retire une paire de guillemets externes uniquement si elle est symétrique."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
        return value[1:-1]
    return value


def _load_dotenv_if_present(env_path: Path) -> None:
    """Charge un fichier .env local sans écraser les variables déjà définies."""
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if not _ENV_KEY_PATTERN.match(key):
            continue
        cleaned = _strip_matching_quotes(value.strip())
        if key not in os.environ:
            os.environ[key] = cleaned


def resolve_sqlite_path(database_url: str | None = None) -> Path:
    """Convertit une URL sqlite:///... en chemin local résolu (sans effet de bord disque)."""
    url = (database_url if database_url is not None else os.getenv("DATABASE_URL", "")).strip()
    if not url:
        return DEFAULT_DB_PATH
    if not url.startswith("sqlite:///"):
        raise ValueError("Seul SQLite (sqlite:///...) est pris en charge.")

    raw_path = url[len("sqlite:///") :].split("?", 1)[0].strip()
    if not raw_path or raw_path == ":memory:":
        raise ValueError("Chemin SQLite fichier valide requis dans DATABASE_URL.")

    candidate = Path(raw_path)
    return candidate if candidate.is_absolute() else (PROJECT_ROOT / candidate).resolve()


@dataclass(frozen=True)
class Settings:
    """Paramètres applicatifs chargés depuis l'environnement (aucun secret en dur)."""

    app_name: str
    app_env: str
    db_path: Path
    schema_path: Path


def get_settings() -> Settings:
    """Retourne les paramètres courants après lecture éventuelle de .env."""
    _load_dotenv_if_present(PROJECT_ROOT / ".env")
    return Settings(
        app_name=os.getenv("APP_NAME", "Illico-Sim"),
        app_env=os.getenv("APP_ENV", "development"),
        db_path=resolve_sqlite_path(),
        schema_path=DEFAULT_SCHEMA_PATH,
    )
