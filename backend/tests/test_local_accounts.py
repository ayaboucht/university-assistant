"""Tests des comptes créés par l’équipe et de la connexion locale."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import get_db
from app.local_accounts import MAX_FAILED_ATTEMPTS, create_local_account
from app.main import create_app
from app.models import User, UserRole
from app.security import issue_token, signing_key

LOGIN = "/auth/login"
STUDENT = "validation-locale@emsi-edu.ma"
ADMIN = "responsable-local@emsi-edu.ma"
TEST_PASSWORD = "Éc0le!42"


def provision(
    engine: Engine,
    settings: Settings,
    email: str,
    role: UserRole = UserRole.STUDENT,
) -> None:
    """Crée dans la base de test un compte comme le ferait la commande."""
    with Session(engine) as session, session.begin():
        create_local_account(
            session, settings, email=email, password=TEST_PASSWORD, role=role
        )


@pytest.mark.parametrize(
    ("email", "role", "document_access"),
    [
        (STUDENT, UserRole.STUDENT, HTTPStatus.FORBIDDEN),
        (ADMIN, UserRole.ADMIN, HTTPStatus.OK),
    ],
)
def test_local_login_uses_the_stored_role(
    client: TestClient,
    db_engine: Engine,
    settings: Settings,
    email: str,
    role: UserRole,
    document_access: HTTPStatus,
) -> None:
    """Vérifie la connexion et la décision d’accès issue de la base."""
    provision(db_engine, settings, email, role)
    login = client.post(
        LOGIN, json={"email": email.upper(), "password": TEST_PASSWORD, "role": "admin"}
    )
    assert login.status_code == HTTPStatus.OK
    assert login.headers["Cache-Control"] == "no-store"
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    profile = client.get("/auth/me", headers=headers)
    assert profile.json()["email"] == email
    assert profile.json()["role"] == role.value
    assert client.get("/documents", headers=headers).status_code == document_access
    with Session(db_engine) as session:
        user = session.scalar(select(User).where(User.email == email))
        assert user is not None and user.password_hash.startswith("$argon2id$")
        assert user.last_login_at is not None
        assert user.password_hash not in profile.text


def test_invalid_credentials_return_the_same_error(
    client: TestClient, db_engine: Engine, settings: Settings
) -> None:
    """Vérifie que les erreurs publiques ne révèlent pas les comptes créés."""
    provision(db_engine, settings, STUDENT)
    attempts = [
        (STUDENT, "mot de passe incorrect"),
        ("inconnu@emsi-edu.ma", TEST_PASSWORD),
        ("externe@example.test", TEST_PASSWORD),
    ]
    errors = []
    for email, password in attempts:
        response = client.post(LOGIN, json={"email": email, "password": password})
        assert response.status_code == HTTPStatus.UNAUTHORIZED
        errors.append(response.json())
    assert errors[0] == errors[1] == errors[2]
    assert errors[0]["code"] == "INVALID_CREDENTIALS"


def test_password_guessing_is_temporarily_blocked(
    client: TestClient, db_engine: Engine, settings: Settings
) -> None:
    """Vérifie le blocage temporaire et la reprise après son expiration."""
    provision(db_engine, settings, STUDENT)
    for _ in range(MAX_FAILED_ATTEMPTS):
        failure = client.post(LOGIN, json={"email": STUDENT, "password": "incorrect"})
        assert failure.status_code == HTTPStatus.UNAUTHORIZED
    payload = {"email": STUDENT, "password": TEST_PASSWORD}
    assert client.post(LOGIN, json=payload).status_code == HTTPStatus.UNAUTHORIZED

    with Session(db_engine) as session, session.begin():
        user = session.scalar(select(User).where(User.email == STUDENT))
        assert user is not None and user.password_locked_until is not None
        user.password_locked_until = datetime.now(UTC) - timedelta(seconds=1)

    assert client.post(LOGIN, json=payload).status_code == HTTPStatus.OK
    with Session(db_engine) as session:
        user = session.scalar(select(User).where(User.email == STUDENT))
        assert user is not None
        assert user.failed_password_attempts == 0
        assert user.password_locked_until is None


def test_inactive_or_unprovisioned_account_cannot_log_in(
    client: TestClient, db_engine: Engine, settings: Settings
) -> None:
    """Refuse un compte désactivé ou dépourvu de mot de passe local."""
    provision(db_engine, settings, STUDENT)
    with Session(db_engine) as session, session.begin():
        user = session.scalar(select(User).where(User.email == STUDENT))
        assert user is not None
        user.is_active = False
        session.add(User(email=ADMIN, role=UserRole.ADMIN))

    for email in (STUDENT, ADMIN):
        response = client.post(LOGIN, json={"email": email, "password": TEST_PASSWORD})
        assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_provisioning_preserves_existing_account(
    db_engine: Engine, settings: Settings
) -> None:
    """Refuse de créer un doublon ou de remplacer son rôle."""
    provision(db_engine, settings, STUDENT)
    with pytest.raises(ValueError, match="existe déjà"):
        provision(db_engine, settings, STUDENT.upper(), UserRole.ADMIN)
    with Session(db_engine) as session:
        user = session.scalar(select(User).where(User.email == STUDENT))
        assert user is not None and user.role == UserRole.STUDENT


def test_provisioning_rejects_a_seven_character_password(
    db_engine: Engine, settings: Settings
) -> None:
    """Refuse les mots de passe sous le minimum de huit caractères."""
    with Session(db_engine) as session, pytest.raises(ValueError, match="de 8 à"):
        create_local_account(
            session,
            settings,
            email=STUDENT,
            password=TEST_PASSWORD[:-1],
            role=UserRole.STUDENT,
        )


def test_dev_login_is_disabled_by_default() -> None:
    """Empêche la connexion fictive avec les paramètres locaux ordinaires."""
    application = create_app(
        Settings(env="dev", dev_login_enabled=False, database_url=None)
    )
    with TestClient(application) as client:
        response = client.post("/auth/dev-login", json={"role": "admin"})
    assert response.status_code == HTTPStatus.NOT_FOUND


def test_old_demo_token_is_refused_when_test_accounts_are_disabled(
    db_engine: Engine, settings: Settings
) -> None:
    """Vérifie qu’un JWT de démonstration ne conserve pas ses droits."""
    settings.dev_login_enabled = False
    application = create_app(settings)

    def override_db() -> Iterator[Session]:
        with Session(db_engine) as session:
            yield session

    application.dependency_overrides[get_db] = override_db
    with Session(db_engine) as session, session.begin():
        user = User(email="dev-admin@example.test", role=UserRole.ADMIN)
        session.add(user)
        session.flush()
        token = issue_token(user, settings, signing_key(settings))

    with TestClient(application) as client:
        response = client.get(
            "/documents", headers={"Authorization": f"Bearer {token}"}
        )
    assert response.status_code == HTTPStatus.UNAUTHORIZED
