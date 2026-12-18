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
    jwt_secret_key: str | None
    jwt_algorithm: str
    jwt_access_token_expire_minutes: int
    lockout_max_attempts: int
    lockout_minutes: int
    login_rate_limit_per_minute: int


def _positive_int_setting(name: str, default: int, maximum: int | None = None) -> int:
    """Lit une valeur entière positive depuis l'environnement."""
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} doit être un entier positif.") from exc
    if value <= 0 or (maximum is not None and value > maximum):
        bound = f" entre 1 et {maximum}" if maximum is not None else " positif"
        raise ValueError(f"{name} doit être un entier{bound}.")
    return value


def get_settings() -> Settings:
    """Retourne les paramètres courants après lecture éventuelle de .env."""
    _load_dotenv_if_present(PROJECT_ROOT / ".env")
    return Settings(
        app_name=os.getenv("APP_NAME", "Illico-Sim"),
        app_env=os.getenv("APP_ENV", "development"),
        db_path=resolve_sqlite_path(),
        schema_path=DEFAULT_SCHEMA_PATH,
        jwt_secret_key=os.getenv("JWT_SECRET_KEY"),
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        jwt_access_token_expire_minutes=_positive_int_setting(
            "JWT_ACCESS_TOKEN_EXPIRE_MINUTES", 15, maximum=60
        ),
        lockout_max_attempts=_positive_int_setting("LOCKOUT_MAX_ATTEMPTS", 5),
        lockout_minutes=_positive_int_setting("LOCKOUT_MINUTES", 15),
        login_rate_limit_per_minute=_positive_int_setting(
            "RATE_LIMIT_LOGIN_PER_MINUTE", 5
        ),
    )
