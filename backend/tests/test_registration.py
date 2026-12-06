"""Teste l’inscription académique et l’attribution des rôles par invitation."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import registration_invitations

REGISTER = "/auth/register"
INVITE = "/admin/users/invitations"
ADMIN = "responsable@emsi-edu.ma"
STUDENT = "etudiante@emsi-edu.ma"
OTHER = "deleguee@emsi-edu.ma"
PASSWORD = "Éc0le!42"


def credentials(token: str) -> dict[str, str]:
    """Construit les en-têtes pour l’identité de test."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def setup_code(settings: Settings) -> str:
    """Configure un code d’initialisation propre au test."""
    code = token_urlsafe(32)
    settings.admin_setup_code = SecretStr(code)
    return code


def registration(email: str, code: str) -> dict[str, str]:
    """Prépare une inscription avec un mot de passe de huit caractères."""
    return {"email": email, "code": code, "password": PASSWORD}


@pytest.fixture
def admin_headers(client: TestClient, setup_code: str) -> dict[str, str]:
    """Crée le premier administrateur comme le ferait le formulaire."""
    response = client.post(REGISTER, json=registration(ADMIN, setup_code))
    assert response.status_code == HTTPStatus.CREATED
    assert response.headers["Cache-Control"] == "no-store"
    return credentials(response.json()["access_token"])


def test_setup_code_can_create_only_one_admin(
    client: TestClient, setup_code: str, admin_headers: dict[str, str]
) -> None:
    """Le compte initial reçoit le rôle admin et le code est consommé."""
    profile = client.get("/auth/me", headers=admin_headers).json()
    assert (profile["email"], profile["role"]) == (ADMIN, "admin")
    response = client.post(REGISTER, json=registration(OTHER, setup_code))
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "INVALID_INVITATION"


def test_setup_code_is_rejected_in_production(
    client: TestClient, settings: Settings, setup_code: str
) -> None:
    """Un déploiement ignore le code d’essai même si la variable est présente."""
    settings.env = "prod"
    response = client.post(REGISTER, json=registration(ADMIN, setup_code))
    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "INVALID_INVITATION"


@pytest.mark.parametrize("role", ["student", "admin"])
def test_registration_uses_invited_role(
    client: TestClient, admin_headers: dict[str, str], role: str
) -> None:
    """Seule l’adresse invitée peut utiliser le code avec le rôle enregistré."""
    invite = client.post(
        INVITE, headers=admin_headers, json={"email": STUDENT.upper(), "role": role}
    )
    assert invite.status_code == HTTPStatus.CREATED
    assert invite.headers["Cache-Control"] == "no-store"
    data = invite.json()
    assert (data["email"], data["role"]) == (STUDENT, role)
    wrong_email = client.post(REGISTER, json=registration(OTHER, data["code"]))
    assert wrong_email.status_code == HTTPStatus.FORBIDDEN
    payload = registration(STUDENT, data["code"])
    assert (
        client.post(REGISTER, json={**payload, "role": "admin"}).status_code
        == HTTPStatus.UNPROCESSABLE_ENTITY
    )
    created = client.post(REGISTER, json=payload)
    assert created.status_code == HTTPStatus.CREATED
    headers = credentials(created.json()["access_token"])
    assert client.get("/auth/me", headers=headers).json()["role"] == role
    reuse = client.post(REGISTER, json=payload)
    assert reuse.status_code == HTTPStatus.FORBIDDEN
    login = client.post("/auth/login", json={"email": STUDENT, "password": PASSWORD})
    assert login.status_code == HTTPStatus.OK
    existing = client.post(INVITE, headers=admin_headers, json={"email": STUDENT})
    assert existing.status_code == HTTPStatus.CONFLICT


def test_only_admin_can_invite(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Refuse une invitation anonyme et une invitation par un étudiant."""
    assert client.post(INVITE, json={"email": OTHER}).status_code == (
        HTTPStatus.UNAUTHORIZED
    )
    invite = client.post(INVITE, headers=admin_headers, json={"email": STUDENT}).json()
    account = client.post(REGISTER, json=registration(STUDENT, invite["code"]))
    assert account.status_code == HTTPStatus.CREATED
    denied = client.post(
        INVITE,
        headers=credentials(account.json()["access_token"]),
        json={"email": OTHER, "role": "admin"},
    )
    assert denied.status_code == HTTPStatus.FORBIDDEN
    assert denied.json()["code"] == "ADMIN_REQUIRED"
    external = client.post(
        INVITE, headers=admin_headers, json={"email": "personne@example.test"}
    )
    assert external.status_code == HTTPStatus.UNPROCESSABLE_ENTITY


def test_new_invitation_replaces_expired_code(
    client: TestClient, db_engine: Engine, admin_headers: dict[str, str]
) -> None:
    """Vérifie l’expiration, le renouvellement et la nouvelle attribution."""
    invite = client.post(INVITE, headers=admin_headers, json={"email": STUDENT}).json()
    original = registration(STUDENT, invite["code"])
    with Session(db_engine) as session, session.begin():
        session.execute(
            update(registration_invitations).values(
                expires_at=datetime.now(UTC) - timedelta(seconds=1)
            )
        )
    assert client.post(REGISTER, json=original).status_code == HTTPStatus.FORBIDDEN

    new_invite = client.post(
        INVITE, headers=admin_headers, json={"email": STUDENT, "role": "admin"}
    ).json()
    assert client.post(REGISTER, json=original).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.post(
            REGISTER, json=registration(STUDENT, new_invite["code"])
        ).status_code
        == HTTPStatus.CREATED
    )


def test_invalid_password_does_not_consume_code(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """L’inscription peut être corrigée après un mot de passe refusé."""
    invite = client.post(INVITE, headers=admin_headers, json={"email": STUDENT}).json()
    payload = registration(STUDENT, invite["code"])
    for invalid_password in (PASSWORD[:-1], " " * 8):
        response = client.post(REGISTER, json={**payload, "password": invalid_password})
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert client.post(REGISTER, json=payload).status_code == HTTPStatus.CREATED
