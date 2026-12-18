"""Script de seed pédagogique : 3 clients, 2 agents PDV, 1 admin (secrets aléatoires éphémères)."""

from __future__ import annotations

import secrets
import sqlite3
import string
from dataclasses import dataclass, field
from pathlib import Path

from backend.app.core.config import get_settings
from backend.app.core.security import hash_secret
from backend.app.db.database import db_session, init_db

_PASSWORD_ALPHABET = string.ascii_letters + string.digits + "!@#$%^&*-_"


@dataclass(frozen=True)
class DemoCredential:
    """Identifiant généré aléatoirement pour affichage unique en console."""

    username: str
    email: str
    role: str
    password: str = field(repr=False)
    pin: str = field(repr=False)
    account_number: str | None
    solde_cents: int | None


@dataclass(frozen=True)
class _DemoUserSpec:
    """Spécification interne d'un compte de démonstration fictif."""

    username: str
    email: str
    role: str
    nom: str | None = None
    prenom: str | None = None
    telephone: str | None = None
    agence_index: int | None = None
    account_number: str | None = None
    account_type: str | None = None
    solde_cents: int | None = None


_DEMO_USERS: tuple[_DemoUserSpec, ...] = (
    _DemoUserSpec("client1", "client1@illico-sim.local", "client", "Kanza", "Amina", "0900000001", None, "CLI-SIM-0001", "client_wallet", 150_000),
    _DemoUserSpec("client2", "client2@illico-sim.local", "client", "Lunda", "Benoit", "0900000002", None, "CLI-SIM-0002", "client_wallet", 80_000),
    _DemoUserSpec("client3", "client3@illico-sim.local", "client", "Mabiala", "Chloe", "0900000003", None, "CLI-SIM-0003", "client_wallet", 25_000),
    _DemoUserSpec("agent1", "agent1@illico-sim.local", "agent_pdv", "Ndiaye", "David", "0900000004", 0, "AGT-SIM-0001", "agent_float", 500_000),
    _DemoUserSpec("agent2", "agent2@illico-sim.local", "agent_pdv", "Okafor", "Elena", "0900000005", 1, "AGT-SIM-0002", "agent_float", 500_000),
    _DemoUserSpec("admin1", "admin1@illico-sim.local", "admin"),
)


def _generate_password(length: int = 16) -> str:
    """Génère un mot de passe aléatoire fort via secrets."""
    return "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(length))


def _generate_pin(digits: int = 6) -> str:
    """Génère un code PIN numérique aléatoire via secrets."""
    return "".join(secrets.choice(string.digits) for _ in range(digits))


def _seed_agences(conn: sqlite3.Connection) -> list[int]:
    """Insère les deux agences fictives et retourne leurs identifiants."""
    agences_spec = (
        ("AG-SIM-01", "Agence Centre Sim", "Ville-Sim-Nord"),
        ("AG-SIM-02", "Agence Sud Sim", "Ville-Sim-Sud"),
    )
    agence_ids: list[int] = []
    for code, nom, ville in agences_spec:
        cur = conn.execute(
            "INSERT INTO agences (code, nom, ville) VALUES (?, ?, ?);",
            (code, nom, ville),
        )
        agence_ids.append(int(cur.lastrowid))
    return agence_ids


def _seed_demo_users(conn: sqlite3.Connection, agence_ids: list[int]) -> list[DemoCredential]:
    """Insère les 6 utilisateurs de démonstration et leurs profils/comptes associés."""
    credentials: list[DemoCredential] = []
    for spec in _DEMO_USERS:
        plain_password = _generate_password()
        plain_pin = _generate_pin()
        username = spec.username.lower()
        email = spec.email.lower()

        user_cur = conn.execute(
            """
            INSERT INTO users (username, email, role, password_hash, pin_hash)
            VALUES (?, ?, ?, ?, ?);
            """,
            (username, email, spec.role, hash_secret(plain_password), hash_secret(plain_pin)),
        )
        user_id = int(user_cur.lastrowid)
        agence_id = agence_ids[spec.agence_index] if spec.agence_index is not None else None

        if spec.nom is not None and spec.prenom is not None and spec.telephone is not None:
            cust_cur = conn.execute(
                """
                INSERT INTO customers (user_id, agence_id, nom, prenom, telephone)
                VALUES (?, ?, ?, ?, ?);
                """,
                (user_id, agence_id, spec.nom, spec.prenom, spec.telephone),
            )
            customer_id = int(cust_cur.lastrowid)
            account_customer_id = customer_id if spec.account_type == "client_wallet" else None
            conn.execute(
                """
                INSERT INTO accounts (customer_id, agence_id, account_number, account_type, solde_cents)
                VALUES (?, ?, ?, ?, ?);
                """,
                (account_customer_id, agence_id, spec.account_number, spec.account_type, spec.solde_cents),
            )

        credentials.append(
            DemoCredential(
                username=username,
                email=email,
                role=spec.role,
                password=plain_password,
                pin=plain_pin,
                account_number=spec.account_number,
                solde_cents=spec.solde_cents,
            )
        )
    return credentials


def _seed_system_accounts(conn: sqlite3.Connection) -> None:
    """Insère le compte technique simulé pour les recharges de crédit."""
    conn.execute(
        """
        INSERT INTO accounts (customer_id, agence_id, account_number, account_type, solde_cents)
        VALUES (NULL, NULL, 'SYS-AIRTIME-001', 'system_airtime', 0);
        """
    )


def seed_demo_data(db_path: Path | str | None = None) -> list[DemoCredential]:
    """Initialise la base et crée les comptes fictifs de démo si la base est vide."""
    if get_settings().app_env.strip().lower() == "production":
        raise RuntimeError("Le seed de démonstration est interdit en environnement production.")

    resolved_db = init_db(db_path=db_path)

    with db_session(resolved_db) as conn:
        conn.execute("BEGIN IMMEDIATE;")
        try:
            existing = conn.execute("SELECT COUNT(*) AS cnt FROM users;").fetchone()["cnt"]
            if existing > 0:
                conn.execute("COMMIT;")
                return []

            agence_ids = _seed_agences(conn)
            credentials = _seed_demo_users(conn, agence_ids)
            _seed_system_accounts(conn)
            conn.execute("COMMIT;")
            return credentials
        except Exception:
            if conn.in_transaction:
                conn.execute("ROLLBACK;")
            raise


def main() -> None:
    """Point d'entrée CLI : affiche les secrets générés une seule fois dans le terminal."""
    creds = seed_demo_data()
    if not creds:
        print("Base déjà initialisée : aucun nouveau compte de démo créé.")
        return

    print("=== Illico-Sim : Comptes de démonstration générés (affichage unique) ===")
    print("AVERTISSEMENT : notez ces identifiants maintenant, ils ne sont stockés nulle part en clair.")
    for item in creds:
        acct_info = (
            f" | compte={item.account_number} | solde={item.solde_cents} cents"
            if item.account_number is not None
            else ""
        )
        print(
            f"- [{item.role}] user={item.username} | email={item.email} "
            f"| password={item.password} | pin={item.pin}{acct_info}"
        )


if __name__ == "__main__":
    main()
