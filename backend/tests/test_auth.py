"""Tests des routes d’authentification et de leurs contrôles d’accès."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Annotated
from unittest.mock import Mock
from uuid import uuid4

import jwt
import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.orm import Session

from app.auth import DEV_ACCOUNTS
from app.config import Settings
from app.db import get_db
from app.dependencies import require_admin
from app.main import create_app
from app.models import User, UserRole
from app.security import JWT_ALGORITHM, JWT_ISSUER_PREFIX, issue_token, signing_key

LOGIN_PATH = "/auth/dev-login"
ME_PATH = "/auth/me"
ADMIN_PATH = "/test/admin"
TEST_SECRET = SecretStr("x" * 32)


@pytest.fixture
def settings() -> Settings:
    """Prépare une configuration de test indépendante du fichier local."""
    return Settings(
        env="dev", dev_login_enabled=True, database_url=None, jwt_secret=TEST_SECRET
    )


@pytest.fixture
def db_session() -> Mock:
    """Isole les tests HTTP de PostgreSQL."""
    return Mock(spec=Session)


@pytest.fixture
def client(settings: Settings, db_session: Mock) -> Iterator[TestClient]:
    """Expose l’API et une route de test protégée par require_admin."""
    app = create_app(settings)

    def override_db() -> Session:
        """Injecte la session utilisée pour observer les accès à la base."""
        return db_session

    @app.get(ADMIN_PATH)
    def admin_endpoint(user: Annotated[User, Depends(require_admin)]) -> dict[str, str]:
        """Vérifie la dépendance sans ajouter de route à l’API publique."""
        return {"role": user.role.value}

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client


def account_for(role: UserRole) -> User:
    """Construit un compte fictif tel qu’il serait chargé par SQLAlchemy."""
    account = DEV_ACCOUNTS[role]
    return User(
        id=uuid4(),
        email=account.email,
        name=account.name,
        first_name=account.first_name,
        role=role,
        is_active=True,
        is_super_admin=False,
        must_change_password=False,
    )


def bearer_header(token: str) -> dict[str, str]:
    """Prépare l’en-tête attendu par les routes protégées."""
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.parametrize("role", list(UserRole))
def test_dev_login_and_me(
    client: TestClient, db_session: Mock, settings: Settings, role: UserRole
) -> None:
    """Vérifie l’émission du JWT et la restitution du profil pour chaque rôle."""
    user = account_for(role)
    db_session.scalar.return_value = user
    db_session.get.return_value = user

    login = client.post(LOGIN_PATH, json={"role": role.value})

    assert login.status_code == HTTPStatus.OK
    assert login.json()["token_type"] == "bearer"
    access_token = login.json()["access_token"]
    claims = jwt.decode(
        access_token,
        signing_key(settings),
        algorithms=[JWT_ALGORITHM],
        issuer=f"{JWT_ISSUER_PREFIX}:{settings.env}",
    )
    assert claims["sub"] == str(user.id)
    assert claims["email"] == user.email
    assert claims["role"] == role.value
    assert claims["name"] == user.name
    assert claims["first_name"] == user.first_name
    assert claims["exp"] - claims["iat"] == settings.jwt_expire_minutes * 60
    assert user.last_login_at is not None
    db_session.commit.assert_called_once()

    me = client.get(ME_PATH, headers=bearer_header(access_token))

    assert me.status_code == HTTPStatus.OK
    assert me.headers["Content-Type"] == "application/json; charset=utf-8"
    assert me.json() == {
        "id": str(user.id),
        "email": user.email,
        "name": user.name,
        "first_name": user.first_name,
        "role": role.value,
        "must_change_password": False,
        "is_super_admin": False,
    }
    db_session.get.assert_called_once_with(User, user.id)


def test_dev_login_is_unavailable_outside_dev() -> None:
    """Vérifie que la connexion fictive est absente en production."""
    app = create_app(
        Settings(
            env="prod",
            dev_login_enabled=True,
            database_url=None,
            jwt_secret=TEST_SECRET,
        )
    )
    with TestClient(app) as client:
        response = client.post(LOGIN_PATH, json={"role": UserRole.ADMIN.value})

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["code"] == "NOT_FOUND"
    assert LOGIN_PATH not in app.openapi()["paths"]


def test_dev_login_rejects_unknown_role(client: TestClient, db_session: Mock) -> None:
    """Vérifie la validation du rôle demandé avant toute écriture."""
    response = client.post(LOGIN_PATH, json={"role": "unknown"})

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "VALIDATION_ERROR"
    db_session.execute.assert_not_called()


def test_dev_login_rejects_inactive_account(
    client: TestClient, db_session: Mock
) -> None:
    """Vérifie que la connexion fictive ne réactive pas un compte désactivé."""
    user = account_for(UserRole.ADMIN)
    user.is_active = False
    db_session.scalar.return_value = user

    response = client.post(LOGIN_PATH, json={"role": UserRole.ADMIN.value})

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "DEV_ACCOUNT_UNAVAILABLE"
    db_session.commit.assert_not_called()


def test_me_requires_bearer_token(client: TestClient, db_session: Mock) -> None:
    """Vérifie le scénario T01 sur une route protégée."""
    response = client.get(ME_PATH)

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["code"] == "AUTH_REQUIRED"
    assert response.headers["WWW-Authenticate"] == "Bearer"
    db_session.get.assert_not_called()


def test_me_rejects_invalid_signature(
    client: TestClient, db_session: Mock, settings: Settings
) -> None:
    """Vérifie qu’un jeton signé avec une autre clé ne donne aucun accès."""
    token = issue_token(account_for(UserRole.STUDENT), settings, "y" * 32)

    response = client.get(ME_PATH, headers=bearer_header(token))

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    db_session.get.assert_not_called()


def test_me_rejects_expired_token(
    client: TestClient, db_session: Mock, settings: Settings
) -> None:
    """Vérifie qu’un JWT expiré ne permet plus de se connecter."""
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(uuid4()),
            "iss": f"{JWT_ISSUER_PREFIX}:{settings.env}",
            "iat": now - timedelta(hours=2),
            "exp": now - timedelta(hours=1),
        },
        signing_key(settings),
        algorithm=JWT_ALGORITHM,
    )

    response = client.get(ME_PATH, headers=bearer_header(token))

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    db_session.get.assert_not_called()


def test_production_rejects_development_token(settings: Settings) -> None:
    """Vérifie que le JWT de développement est lié à son environnement."""
    token = issue_token(account_for(UserRole.ADMIN), settings, signing_key(settings))
    app = create_app(Settings(env="prod", database_url=None, jwt_secret=TEST_SECRET))
    with TestClient(app) as client:
        response = client.get(ME_PATH, headers=bearer_header(token))

    assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_me_rejects_disabled_user(
    client: TestClient, db_session: Mock, settings: Settings
) -> None:
    """Vérifie la désactivation d’un compte après l’émission du JWT."""
    user = account_for(UserRole.STUDENT)
    token = issue_token(user, settings, signing_key(settings))
    user.is_active = False
    db_session.get.return_value = user

    response = client.get(ME_PATH, headers=bearer_header(token))

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "ACCOUNT_INACTIVE"


def test_student_cannot_access_admin_route(
    client: TestClient, db_session: Mock, settings: Settings
) -> None:
    """Vérifie le refus administrateur demandé par le scénario T02."""
    user = account_for(UserRole.STUDENT)
    db_session.get.return_value = user
    token = issue_token(user, settings, signing_key(settings))

    response = client.get(ADMIN_PATH, headers=bearer_header(token))

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "ADMIN_REQUIRED"


def test_admin_access_uses_current_database_role(
    client: TestClient, db_session: Mock, settings: Settings
) -> None:
    """Vérifie qu’un accès admin est révoqué dès le changement du rôle en base."""
    user = account_for(UserRole.ADMIN)
    db_session.get.return_value = user
    token = issue_token(user, settings, signing_key(settings))
    headers = bearer_header(token)

    allowed = client.get(ADMIN_PATH, headers=headers)
    user.role = UserRole.STUDENT
    denied = client.get(ADMIN_PATH, headers=headers)

    assert allowed.status_code == HTTPStatus.OK
    assert denied.status_code == HTTPStatus.FORBIDDEN
