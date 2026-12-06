"""Tests de la connexion académique et des codes à usage unique."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http import HTTPStatus
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import User, microsoft_codes

LOGIN = "/auth/microsoft/login"
CALLBACK = "/auth/microsoft/callback"
EXCHANGE = "/auth/token"
FRONTEND_ORIGIN = "http://127.0.0.1:3000"
VERIFIER = "v" * 43
CHALLENGE = sha256(VERIFIER.encode()).hexdigest()
STATE = "microsoft-test-state"
ADMIN = "responsable@emsi-edu.ma"
STUDENT = "validation@emsi-edu.ma"


@pytest.fixture
def settings() -> Settings:
    """Prépare un tenant et une application réservés aux tests."""
    return Settings(
        env="dev",
        database_url=None,
        jwt_secret=SecretStr("x" * 32),
        ms_tenant_id=str(uuid4()),
        ms_client_id=str(uuid4()),
        ms_client_secret=SecretStr("client-secret-fictif"),
        frontend_url=FRONTEND_ORIGIN,
        allowed_domains="emsi-edu.ma",
        admin_emails=ADMIN,
    )


def provider(settings: Settings, account_email: str, **changes: object) -> Mock:
    """Simule la découverte MSAL et le profil d’un compte académique."""
    client = Mock()
    client.initiate_auth_code_flow.return_value = {
        "state": STATE,
        "auth_uri": "https://login.microsoftonline.com/authorize",
    }
    client.acquire_token_by_auth_code_flow.return_value = {
        "id_token_claims": {
            "tid": settings.ms_tenant_id,
            "oid": str(uuid4()),
            "aud": settings.ms_client_id,
            "iss": f"https://login.microsoftonline.com/{settings.ms_tenant_id}/v2.0",
            "email": account_email,
            "name": "Utilisateur académique",
            "given_name": "Utilisateur",
            **changes,
        }
    }
    return client


def start_login(client: TestClient) -> None:
    """Vérifie que le démarrage redirige vers Microsoft."""
    response = client.get(
        LOGIN, params={"code_challenge": CHALLENGE}, follow_redirects=False
    )
    assert response.status_code == HTTPStatus.SEE_OTHER
    assert response.headers["Location"].startswith("https://login.microsoftonline.com/")


def finish_login(client: TestClient) -> str:
    """Reçoit le code local renvoyé à Next.js après le retour Microsoft."""
    response = client.get(
        CALLBACK,
        params={"state": STATE, "code": "microsoft-code"},
        follow_redirects=False,
    )
    assert response.status_code == HTTPStatus.SEE_OTHER
    url = urlparse(response.headers["Location"])
    assert url.path == "/auth/callback"
    assert response.headers["Cache-Control"] == "no-store"
    return parse_qs(url.query)["code"][0]


@pytest.mark.parametrize(("email", "role"), [(STUDENT, "student"), (ADMIN, "admin")])
def test_academic_account_receives_database_role_and_one_use_token(
    client: TestClient, settings: Settings, email: str, role: str
) -> None:
    """Vérifie le compte, la preuve de connexion et le refus d’une réutilisation."""
    microsoft = provider(settings, email)
    with patch("app.microsoft.create_microsoft_client", return_value=microsoft):
        start_login(client)
        code = finish_login(client)
        replay = client.get(
            CALLBACK, params={"state": STATE, "code": "same"}, follow_redirects=False
        )

    assert (
        replay.headers["Location"] == f"{FRONTEND_ORIGIN}/login?error=microsoft-login"
    )
    assert microsoft.acquire_token_by_auth_code_flow.call_count == 1
    wrong = client.post(EXCHANGE, json={"code": code, "code_verifier": "w" * 43})
    assert wrong.status_code == HTTPStatus.UNAUTHORIZED
    payload = {"code": code, "code_verifier": VERIFIER}
    exchange = client.post(EXCHANGE, json=payload)
    assert exchange.status_code == HTTPStatus.OK
    token = exchange.json()["access_token"]
    profile = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {token}"}
    ).json()
    assert profile["email"] == email
    assert profile["role"] == role
    assert profile["name"] == "Utilisateur académique"
    assert client.post(EXCHANGE, json=payload).status_code == HTTPStatus.UNAUTHORIZED


@pytest.mark.parametrize(
    "changes", [{"tid": str(UUID(int=0))}, {"email": "test@example.test"}]
)
def test_foreign_tenant_or_domain_is_refused(
    client: TestClient, settings: Settings, changes: dict[str, object]
) -> None:
    """Refuse un compte hors du tenant ou du domaine attendu."""
    with patch(
        "app.microsoft.create_microsoft_client",
        return_value=provider(settings, STUDENT, **changes),
    ):
        start_login(client)
        response = client.get(
            CALLBACK,
            params={"state": STATE, "code": "microsoft-code"},
            follow_redirects=False,
        )
    assert (
        response.headers["Location"]
        == f"{FRONTEND_ORIGIN}/login?error=microsoft-account"
    )


def test_disabled_account_cannot_exchange_code(
    client: TestClient, settings: Settings, db_engine: Engine
) -> None:
    """Relit l’état du compte avant de créer le JWT."""
    with patch(
        "app.microsoft.create_microsoft_client",
        return_value=provider(settings, STUDENT),
    ):
        start_login(client)
        code = finish_login(client)
    with Session(db_engine) as session, session.begin():
        user = session.scalar(select(User).where(User.email == STUDENT))
        assert user is not None
        user.is_active = False
    response = client.post(EXCHANGE, json={"code": code, "code_verifier": VERIFIER})
    assert response.status_code == HTTPStatus.FORBIDDEN


def test_expired_auth_code_is_refused(
    client: TestClient, settings: Settings, db_engine: Engine
) -> None:
    """Refuse un échange effectué après son délai de validité."""
    with patch(
        "app.microsoft.create_microsoft_client",
        return_value=provider(settings, STUDENT),
    ):
        start_login(client)
        code = finish_login(client)
    with Session(db_engine) as session, session.begin():
        session.execute(
            update(microsoft_codes).values(
                expires_at=datetime.now(UTC) - timedelta(seconds=1)
            )
        )
    response = client.post(EXCHANGE, json={"code": code, "code_verifier": VERIFIER})
    assert response.status_code == HTTPStatus.UNAUTHORIZED


def test_unconfigured_login_produces_controlled_error(
    client: TestClient, settings: Settings
) -> None:
    """Indique que l’inscription Entra manque sans créer de compte."""
    settings.ms_client_id = ""
    response = client.get(LOGIN, params={"code_challenge": CHALLENGE})
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json()["code"] == "MICROSOFT_UNAVAILABLE"
