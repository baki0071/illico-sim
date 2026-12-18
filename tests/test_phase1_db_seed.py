"""Tests Phase 1 : schéma SQLite, PRAGMA WAL/foreign_keys, contraintes CHECK, config, sécurité et seed démo."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from backend.app.core.config import _load_dotenv_if_present, resolve_sqlite_path
from backend.app.core.security import MAX_SECRET_LENGTH, hash_secret, verify_secret
from backend.app.db.database import db_session, init_db
from backend.app.db.seed import DemoCredential, seed_demo_data


def test_pragmas_foreign_keys_and_wal_enabled(temp_db_path: Path) -> None:
    """Chaque connexion doit activer foreign_keys=1, trusted_schema=0 et journal_mode=wal."""
    with db_session(temp_db_path) as conn:
        fk = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        ts = conn.execute("PRAGMA trusted_schema;").fetchone()[0]
        jm = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        assert fk == 1
        assert ts == 0
        assert jm.lower() == "wal"


def test_schema_tables_mvp_present_and_phase2_excluded(temp_db_path: Path) -> None:
    """Vérifie la présence des 8 tables MVP et l'absence des tables Phase 2."""
    with db_session(temp_db_path) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%';"
        ).fetchall()
        table_names = {r["name"] for r in rows}

    assert table_names == {
        "agences",
        "users",
        "customers",
        "accounts",
        "transactions",
        "withdrawal_codes",
        "login_events",
        "audit_log",
    }
    for deferred in ("events", "alerts", "incidents", "agent_actions"):
        assert deferred not in table_names


def test_check_constraints_strict_integers_and_invariants(temp_db_path: Path) -> None:
    """Les contraintes CHECK bloquent montants <= 0, soldes < 0, flottants/textes non numériques et casse dupliquée."""
    with db_session(temp_db_path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO users (username, email, role, password_hash, pin_hash)
                VALUES ('bad', 'bad@illico-sim.local', 'superadmin', 'h1', 'h2');
                """
            )

        conn.execute(
            """
            INSERT INTO users (username, email, role, password_hash, pin_hash)
            VALUES ('u1', 'u1@illico-sim.local', 'client', 'h1', 'h2');
            """
        )
        # Unicité insensible à la casse / minuscules obligatoires
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO users (username, email, role, password_hash, pin_hash)
                VALUES ('U1', 'other@illico-sim.local', 'client', 'h1', 'h2');
                """
            )

        conn.execute(
            """
            INSERT INTO customers (user_id, nom, prenom, telephone)
            VALUES (1, 'Test', 'User', '0900000099');
            """
        )
        conn.execute(
            "INSERT INTO agences (code, nom, ville) VALUES ('AG-TEST', 'Agence test', 'Ville test');"
        )

        # Solde négatif, flottant ou texte interdit
        for bad_balance in (-1, 10.5, "not-an-integer"):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO accounts (customer_id, account_number, account_type, solde_cents)
                    VALUES (1, ?, 'client_wallet', ?);
                    """,
                    (f"CLI-BAD-{bad_balance}", bad_balance),
                )

        # client_wallet sans customer_id interdit
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO accounts (customer_id, account_number, account_type, solde_cents)
                VALUES (NULL, 'CLI-ORPHAN', 'client_wallet', 100);
                """
            )

        invalid_account_links = (
            (1, None, "AGT-WITH-CUSTOMER", "agent_float"),
            (1, 1, "CLI-WITH-AGENCY", "client_wallet"),
            (None, 1, "SYS-WITH-AGENCY", "system_airtime"),
            (1, None, "SYS-WITH-CUSTOMER", "system_airtime"),
        )
        for customer_id, agence_id, account_number, account_type in invalid_account_links:
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO accounts (customer_id, agence_id, account_number, account_type, solde_cents)
                    VALUES (?, ?, ?, ?, 100);
                    """,
                    (customer_id, agence_id, account_number, account_type),
                )

        conn.execute(
            """
            INSERT INTO accounts (customer_id, agence_id, account_number, account_type, solde_cents)
            VALUES (NULL, 1, 'AGT-OK', 'agent_float', 1000);
            """
        )
        conn.execute(
            """
            INSERT INTO accounts (customer_id, agence_id, account_number, account_type, solde_cents)
            VALUES (NULL, NULL, 'SYS-OK', 'system_airtime', 0);
            """
        )

        conn.execute(
            """
            INSERT INTO accounts (customer_id, account_number, account_type, solde_cents)
            VALUES (1, 'CLI-OK-1', 'client_wallet', 1000);
            """
        )

        # Montant nul, négatif, flottant ou texte interdit dans transactions
        for bad_amount in (0, -500, 12.5, "not-an-integer"):
            with pytest.raises(sqlite3.IntegrityError):
                conn.execute(
                    """
                    INSERT INTO transactions (
                        reference, idempotency_key, type, account_id,
                        montant_cents, frais_cents, solde_apres_cents, created_by_user_id
                    )
                    VALUES (?, ?, 'cash_in', 1, ?, 0, 1000, 1);
                    """,
                    (f"REF-{bad_amount}", f"IDEMP-{bad_amount}", bad_amount),
                )

        # Frais négatifs et solde_apres négatif interdits
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO transactions (
                    reference, idempotency_key, type, account_id,
                    montant_cents, frais_cents, solde_apres_cents, created_by_user_id
                )
                VALUES ('REF-FEE', 'IDEMP-FEE', 'cash_in', 1, 100, -1, 1100, 1);
                """
            )
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO transactions (
                    reference, idempotency_key, type, account_id,
                    montant_cents, frais_cents, solde_apres_cents, created_by_user_id
                )
                VALUES ('REF-AFTER', 'IDEMP-AFTER', 'cash_in', 1, 100, 0, -5, 1);
                """
            )

        # Montant <= 0 interdit dans withdrawal_codes
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO withdrawal_codes (account_id, code_hash, montant_cents, expires_at)
                VALUES (1, 'hash', 0, '2026-12-31T23:59:59Z');
                """
            )


def test_ledger_idempotency_scope_and_append_only_triggers(temp_db_path: Path) -> None:
    """L'idempotence est scopée par (user, account, key) et les journaux sont immuables."""
    with db_session(temp_db_path) as conn:
        conn.execute(
            "INSERT INTO users (username, email, role, password_hash, pin_hash) VALUES ('u1', 'u1@illico-sim.local', 'client', 'h1', 'h2');"
        )
        conn.execute(
            "INSERT INTO users (username, email, role, password_hash, pin_hash) VALUES ('u2', 'u2@illico-sim.local', 'client', 'h1', 'h2');"
        )
        conn.execute("INSERT INTO customers (user_id, nom, prenom, telephone) VALUES (1, 'A', 'A', '0900000011');")
        conn.execute("INSERT INTO customers (user_id, nom, prenom, telephone) VALUES (2, 'B', 'B', '0900000012');")
        conn.execute("INSERT INTO accounts (customer_id, account_number, account_type, solde_cents) VALUES (1, 'CLI-1', 'client_wallet', 1000);")
        conn.execute("INSERT INTO accounts (customer_id, account_number, account_type, solde_cents) VALUES (2, 'CLI-2', 'client_wallet', 1000);")

        conn.execute(
            """
            INSERT INTO transactions (
                reference, idempotency_key, type, account_id,
                montant_cents, frais_cents, solde_apres_cents, created_by_user_id
            )
            VALUES ('REF-1', 'SAME-KEY', 'cash_in', 1, 500, 0, 1500, 1);
            """
        )
        # Même acteur + même compte + même clé -> bloqué
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO transactions (
                    reference, idempotency_key, type, account_id,
                    montant_cents, frais_cents, solde_apres_cents, created_by_user_id
                )
                VALUES ('REF-2', 'SAME-KEY', 'cash_in', 1, 500, 0, 2000, 1);
                """
            )
        # Acteur/compte différent avec la même clé -> autorisé (pas de collision inter-utilisateurs)
        conn.execute(
            """
            INSERT INTO transactions (
                reference, idempotency_key, type, account_id,
                montant_cents, frais_cents, solde_apres_cents, created_by_user_id
            )
            VALUES ('REF-3', 'SAME-KEY', 'cash_in', 2, 500, 0, 1500, 2);
            """
        )

        # Triggers append-only sur transactions et audit_log
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("UPDATE transactions SET montant_cents = 1 WHERE id = 1;")
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM transactions WHERE id = 1;")

        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO audit_log (actor_user_id, action, target_type, details_json) VALUES (1, 'x', 'y', 'not-json');"
            )
        conn.execute(
            "INSERT INTO audit_log (actor_user_id, action, target_type, details_json) VALUES (1, 'x', 'y', '{\"ok\": true}');"
        )
        with pytest.raises(sqlite3.DatabaseError):
            conn.execute("DELETE FROM audit_log WHERE id = 1;")


def test_foreign_key_constraint_enforced(temp_db_path: Path) -> None:
    """Une clé étrangère inexistante doit être rejetée par SQLite."""
    with db_session(temp_db_path) as conn:
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                """
                INSERT INTO customers (user_id, nom, prenom, telephone)
                VALUES (9999, 'Orphelin', 'Test', '0900000088');
                """
            )


def test_config_and_security_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie le parsing .env, resolve_sqlite_path, init_db manquant et bornes Argon2id."""
    env_file = tmp_path / ".env"
    env_file.write_text("DATABASE_URL=\"sqlite:///./data/custom.db\"\nAPP_NAME='SimApp'\n", encoding="utf-8")
    monkeypatch.setenv("APP_NAME", "KeepExisting")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    _load_dotenv_if_present(env_file)
    assert resolve_sqlite_path().name == "custom.db"

    with pytest.raises(ValueError):
        resolve_sqlite_path("postgresql://user:pass@localhost/db")
    with pytest.raises(ValueError):
        resolve_sqlite_path("sqlite:///:memory:")
    with pytest.raises(FileNotFoundError):
        init_db(db_path=tmp_path / "x.db", schema_path=tmp_path / "missing.sql")

    with pytest.raises(ValueError):
        hash_secret("")
    with pytest.raises(ValueError):
        hash_secret("   ")
    with pytest.raises(ValueError):
        hash_secret("a" * (MAX_SECRET_LENGTH + 1))

    hashed = hash_secret("ValidSecret123!")
    assert verify_secret(hashed, "ValidSecret123!") is True
    assert verify_secret(hashed, "WrongSecret123!") is False
    assert verify_secret(hashed, "") is False
    assert verify_secret("not-a-hash", "ValidSecret123!") is False
    assert verify_secret(hashed, "a" * (MAX_SECRET_LENGTH + 1)) is False


def test_seed_demo_data_roles_hashes_random_secrets_and_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Le seed crée 3 clients, 2 agents PDV, 1 admin avec Argon2id et garde-fous."""
    db_one = tmp_path / "seed_one.db"
    db_two = tmp_path / "seed_two.db"

    creds_one = seed_demo_data(db_one)
    creds_two = seed_demo_data(db_two)

    assert len(creds_one) == 6
    roles = [c.role for c in creds_one]
    assert roles.count("client") == 3
    assert roles.count("agent_pdv") == 2
    assert roles.count("admin") == 1

    # Secrets aléatoires (mots de passe ET PINs distincts entre exécutions)
    for c1, c2 in zip(creds_one, creds_two):
        assert c1.password != c2.password
        assert c1.pin != c2.pin

    # repr() de DemoCredential ne doit jamais exposer password ou pin
    sample_repr = repr(creds_one[0])
    assert creds_one[0].password not in sample_repr
    assert creds_one[0].pin not in sample_repr
    assert isinstance(DemoCredential("u", "u@illico-sim.local", "client", "p", "123456", None, None), DemoCredential)

    with db_session(db_one) as conn:
        agences = conn.execute("SELECT code FROM agences ORDER BY code;").fetchall()
        users = conn.execute("SELECT id, username, role, password_hash, pin_hash FROM users;").fetchall()
        accounts = conn.execute(
            "SELECT account_number, account_type, customer_id, agence_id, solde_cents FROM accounts;"
        ).fetchall()
        admin_row = conn.execute("SELECT id FROM users WHERE username = 'admin1';").fetchone()
        admin_cust = conn.execute("SELECT id FROM customers WHERE user_id = ?;", (admin_row["id"],)).fetchone()

    assert [a["code"] for a in agences] == ["AG-SIM-01", "AG-SIM-02"]
    assert admin_cust is None
    assert len(users) == 6
    assert len(accounts) == 6
    assert any(a["account_number"] == "SYS-AIRTIME-001" and a["account_type"] == "system_airtime" for a in accounts)
    assert all(type(a["solde_cents"]) is int and a["solde_cents"] >= 0 for a in accounts)
    assert all(
        account["customer_id"] is None and account["agence_id"] is not None
        for account in accounts
        if account["account_type"] == "agent_float"
    )
    assert all(
        account["customer_id"] is None and account["agence_id"] is None
        for account in accounts
        if account["account_type"] == "system_airtime"
    )

    cred_map = {c.username: c for c in creds_one}
    for row in users:
        cred = cred_map[row["username"]]
        assert row["password_hash"].startswith("$argon2id$")
        assert row["pin_hash"].startswith("$argon2id$")
        assert verify_secret(row["password_hash"], cred.password)
        assert verify_secret(row["pin_hash"], cred.pin)

    # Idempotence
    assert seed_demo_data(db_one) == []

    # Garde-fou production
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(RuntimeError):
        seed_demo_data(tmp_path / "prod_blocked.db")
