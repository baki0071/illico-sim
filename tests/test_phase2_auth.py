"""Tests d'intégration Phase 2 : authentification, verrouillage, JWT et RBAC."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from backend.app.api.dependencies import require_roles
from backend.app.db.database import db_session
from backend.app.db.seed import DemoCredential, seed_demo_data
from backend.app.main import create_app
from backend.app.routers.auth import limiter
from backend.app.services.auth import AuthenticationFailed, verify_user_pin

_TEST_JWT_SECRET = "test-only-key-for-illico-sim-tests-" + ("x" * 40)


@pytest.fixture()
def auth_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Any:
    monkeypatch.setenv("APP_ENV", "development")
    monkeypatch.setenv("JWT_SECRET_KEY", _TEST_JWT_SECRET)
    monkeypatch.setenv("JWT_ALGORITHM", "HS256")
    db_path = tmp_path / "phase2_auth.db"
    credentials = seed_demo_data(db_path)
    users = {item.username: item for item in credentials}
    limiter.reset()
    app = create_app(db_path)
    with TestClient(app) as client:
        yield client, db_path, users
    limiter.reset()


def _login(client: TestClient, credential: DemoCredential) -> dict[str, str]:
    response = client.post(
        "/auth/login",
        json={"username": credential.username, "password": credential.password},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_login_issues_short_lived_jwt_and_records_audit(auth_client: Any) -> None:
    client, db_path, users = auth_client
    credential = users["client1"]

    response = client.post(
        "/auth/login",
        json={"username": credential.username, "password": credential.password},
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    token = response.json()["access_token"]
    claims = jwt.decode(token, _TEST_JWT_SECRET, algorithms=["HS256"])
    assert set(claims) == {"sub", "role", "iat", "exp"}
    assert claims["sub"] == "1"
    assert claims["role"] == "client"
    assert claims["exp"] - claims["iat"] == 15 * 60

    current = client.get(
        "/auth/me?user_id=2", headers={"Authorization": f"Bearer {token}"}
    )
    assert current.status_code == 200
    assert current.json() == {"id": 1, "username": "client1", "role": "client"}

    with db_session(db_path) as conn:
        events = conn.execute(
            "SELECT event_type FROM login_events WHERE user_id = 1;"
        ).fetchall()
        audit = conn.execute(
            "SELECT action, details_json FROM audit_log WHERE actor_user_id = 1;"
        ).fetchall()
    assert [row["event_type"] for row in events] == ["login_success"]
    assert [row["action"] for row in audit] == ["auth.login.success"]
    assert all(credential.password not in row["details_json"] for row in audit)


def test_login_errors_are_generic_and_queries_are_parameterized(auth_client: Any) -> None:
    client, db_path, users = auth_client
    wrong_password = client.post(
        "/auth/login",
        json={"username": "client1", "password": "incorrect-password"},
    )
    unknown_user = client.post(
        "/auth/login",
        json={"username": "' OR 1=1 --", "password": "incorrect-password"},
    )

    assert wrong_password.status_code == unknown_user.status_code == 401
    assert wrong_password.json() == unknown_user.json()
    with db_session(db_path) as conn:
        known_events = conn.execute(
            "SELECT event_type FROM login_events WHERE user_id = 1;"
        ).fetchall()
        unknown_event = conn.execute(
            """
            SELECT event_type, user_id FROM login_events
            WHERE identifier_attempted = ?;
            """,
            ("' or 1=1 --",),
        ).fetchone()
        audit = conn.execute(
            "SELECT action FROM audit_log WHERE actor_user_id = 1;"
        ).fetchall()
    assert [row["event_type"] for row in known_events] == ["login_failed"]
    assert unknown_event["event_type"] == "login_failed"
    assert unknown_event["user_id"] is None
    assert [row["action"] for row in audit] == ["auth.login.failed"]
    assert users["client1"].password not in wrong_password.text


def test_login_lockout_and_successful_login_resets_failures(auth_client: Any) -> None:
    client, db_path, users = auth_client
    credential = users["client1"]
    valid_token = _login(client, credential)
    limiter.reset()

    for _ in range(5):
        response = client.post(
            "/auth/login",
            json={"username": credential.username, "password": "wrong-password"},
        )
        assert response.status_code == 401

    with db_session(db_path) as conn:
        user = conn.execute(
            "SELECT failed_login_attempts, locked_until FROM users WHERE username = ?;",
            (credential.username,),
        ).fetchone()
        locked_events = conn.execute(
            """
            SELECT COUNT(*) AS count FROM login_events
            WHERE user_id = 1 AND event_type = 'account_locked';
            """
        ).fetchone()["count"]
    assert user["failed_login_attempts"] == 5
    assert user["locked_until"] is not None
    assert locked_events == 1
    assert client.get("/auth/me", headers=valid_token).status_code == 401
    limiter.reset()
    assert client.post(
        "/auth/login",
        json={"username": credential.username, "password": credential.password},
    ).status_code == 401
    with db_session(db_path) as conn:
        locked_audit = conn.execute(
            "SELECT action FROM audit_log WHERE actor_user_id = 1 ORDER BY id DESC LIMIT 1;"
        ).fetchone()
        locked_events = conn.execute(
            """
            SELECT COUNT(*) AS count FROM login_events
            WHERE user_id = 1 AND event_type = 'account_locked';
            """
        ).fetchone()["count"]
    assert locked_audit["action"] == "auth.login.locked"
    assert locked_events == 2

    limiter.reset()
    with db_session(db_path) as conn:
        conn.execute(
            """
            UPDATE users
            SET locked_until = '2000-01-01T00:00:00Z', failed_login_attempts = 5
            WHERE username = ?;
            """,
            (credential.username,),
        )
    success = client.post(
        "/auth/login",
        json={"username": credential.username, "password": credential.password},
    )
    assert success.status_code == 200
    with db_session(db_path) as conn:
        reset = conn.execute(
            "SELECT failed_login_attempts, locked_until FROM users WHERE username = ?;",
            (credential.username,),
        ).fetchone()
    assert reset["failed_login_attempts"] == 0
    assert reset["locked_until"] is None


def test_pin_success_failure_lockout_and_audit(auth_client: Any) -> None:
    client, db_path, users = auth_client
    credential = users["client2"]
    headers = _login(client, credential)

    assert client.post(
        "/auth/verify-pin", json={"pin": credential.pin}, headers=headers
    ).status_code == 200
    limiter.reset()
    for _ in range(5):
        response = client.post(
            "/auth/verify-pin", json={"pin": "000000"}, headers=headers
        )
        assert response.status_code == 401

    assert client.get("/auth/me", headers=headers).status_code == 401
    limiter.reset()
    assert client.post(
        "/auth/verify-pin", json={"pin": credential.pin}, headers=headers
    ).status_code == 401
    with pytest.raises(AuthenticationFailed):
        verify_user_pin(db_path, 2, credential.pin, "testclient", "pytest")
    with db_session(db_path) as conn:
        user = conn.execute(
            "SELECT failed_pin_attempts, locked_until FROM users WHERE username = ?;",
            (credential.username,),
        ).fetchone()
        events = conn.execute(
            "SELECT event_type FROM login_events WHERE user_id = 2 ORDER BY id;"
        ).fetchall()
        actions = conn.execute(
            "SELECT action FROM audit_log WHERE actor_user_id = 2 ORDER BY id;"
        ).fetchall()
    assert user["failed_pin_attempts"] == 5
    assert user["locked_until"] is not None
    assert [row["event_type"] for row in events] == [
        "login_success",
        "pin_success",
        "pin_failed",
        "pin_failed",
        "pin_failed",
        "pin_failed",
        "pin_failed",
        "account_locked",
        "account_locked",
        "account_locked",
    ]
    assert [row["action"] for row in actions] == [
        "auth.login.success",
        "auth.pin.success",
        "auth.pin.failed",
        "auth.pin.failed",
        "auth.pin.failed",
        "auth.pin.failed",
        "auth.pin.failed",
        "auth.pin.locked",
        "auth.pin.locked",
    ]


def test_invalid_or_stale_token_and_account_status_are_rejected(auth_client: Any) -> None:
    client, db_path, users = auth_client
    headers = _login(client, users["client3"])

    assert client.get("/auth/me").status_code == 401
    assert client.get(
        "/auth/me", headers={"Authorization": "Bearer invalid"}
    ).status_code == 401

    with db_session(db_path) as conn:
        conn.execute(
            "UPDATE users SET is_active = 0 WHERE username = ?;",
            ("client3",),
        )
    assert client.get("/auth/me", headers=headers).status_code == 401


def test_role_dependencies_enforce_403_and_401(auth_client: Any) -> None:
    _, db_path, users = auth_client
    app = create_app(db_path)

    @app.get("/test/agent")
    def agent_endpoint(current_user: dict = Depends(require_roles("agent_pdv"))):
        return {"role": current_user["role"]}

    @app.get("/test/admin")
    def admin_endpoint(current_user: dict = Depends(require_roles("admin"))):
        return {"role": current_user["role"]}

    with TestClient(app) as client:
        assert client.get("/test/agent").status_code == 401
        client_headers = _login(client, users["client1"])
        agent_headers = _login(client, users["agent1"])
        admin_headers = _login(client, users["admin1"])

        assert client.get("/test/agent", headers=client_headers).status_code == 403
        assert client.get("/test/admin", headers=client_headers).status_code == 403
        assert client.get("/test/admin", headers=agent_headers).status_code == 403
        assert client.get("/test/agent", headers=agent_headers).json() == {
            "role": "agent_pdv"
        }
        assert client.get("/test/admin", headers=admin_headers).json() == {
            "role": "admin"
        }


def test_login_and_pin_requests_are_validated_and_rate_limited(auth_client: Any) -> None:
    client, _, users = auth_client
    malformed = client.post(
        "/auth/login", json={"username": 1, "password": "password"}
    )
    assert malformed.status_code == 422

    limiter.reset()
    for _ in range(5):
        response = client.post(
            "/auth/login",
            json={"username": "unknown-user", "password": "wrong-password"},
        )
        assert response.status_code == 401
    assert client.post(
        "/auth/login",
        json={"username": "unknown-user", "password": "wrong-password"},
    ).status_code == 429

    limiter.reset()
    headers = _login(client, users["client1"])
    assert client.post(
        "/auth/verify-pin", json={"pin": "12345x"}, headers=headers
    ).status_code == 422


def test_production_startup_is_blocked_with_process_local_rate_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", _TEST_JWT_SECRET)
    with pytest.raises(RuntimeError, match="stockage partagé"):
        with TestClient(create_app(tmp_path / "production.db")):
            pass
