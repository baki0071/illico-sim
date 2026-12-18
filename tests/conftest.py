"""Fixtures pytest partagées avec base SQLite temporaire isolée."""

from __future__ import annotations

from pathlib import Path

import pytest

from backend.app.db.database import init_db


@pytest.fixture()
def temp_db_path(tmp_path: Path) -> Path:
    """Crée une base SQLite temporaire initialisée depuis docs/schema.sql."""
    db_file = tmp_path / "test_illico_sim.db"
    return init_db(db_path=db_file)
