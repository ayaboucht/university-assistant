"""Tests du changement et de la récupération des mots de passe."""

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from hashlib import sha256
from http import HTTPStatus
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app import registration_mail
from app.config import Settings
from app.local_accounts import create_local_account
from app.models import User, UserRole, password_reset_requests

LOGIN = "/auth/login"
CHANGE = "/auth/password/change"
FORGOT = "/auth/password/forgot"
RESET = "/auth/password/reset"
STUDENT = "recuperation@emsi-edu.ma"
UNKNOWN = "inconnu@emsi-edu.ma"
PASSWORD = "Éc0le!42"
NEW_PASSWORD = "Nouveau!2026"


def authorization(token: str) -> dict[str, str]:
    """Prépare le jeton utilisé par les routes protégées."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def account(db_engine: Engine, settings: Settings) -> str:
    """Crée un compte local académique pour la récupération."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session, settings, email=STUDENT, password=PASSWORD, role=UserRole.STUDENT
        )
    return STUDENT


def login(client: TestClient, email: str, password: str) -> dict[str, str]:
    """Connecte un compte de test."""
    result = client.post(LOGIN, json={"email": email, "password": password})
    assert result.status_code == HTTPStatus.OK
    return authorization(result.json()["access_token"])


def emailed_token(message: EmailMessage) -> str:
    """Récupère le secret depuis le lien de l’e-mail simulé."""
    url = next(
        line
        for line in message.get_content().splitlines()
        if "/reset-password#token=" in line
    )
    return parse_qs(urlsplit(url).fragment)["token"][0]


def test_personal_password_change_requires_current_password_and_revokes_sessions(
    client: TestClient, account: str
) -> None:
    """Vérifie l’ancien mot de passe et révoque tous les jetons précédents."""
    first = login(client, account, PASSWORD)
    second = login(client, account, PASSWORD)
    payload = {"current_password": PASSWORD, "password": NEW_PASSWORD}
    assert client.post(CHANGE, json=payload).status_code == HTTPStatus.UNAUTHORIZED
    wrong = client.post(
        CHANGE,
        headers=first,
        json={
            "current_password": "incorrect",
            "password": NEW_PASSWORD,
        },
    )
    assert wrong.status_code == HTTPStatus.FORBIDDEN
    assert wrong.json()["code"] == "INVALID_CURRENT_PASSWORD"
    for invalid in (PASSWORD, "court", " " * 8):
        assert (
            client.post(
                CHANGE,
                headers=first,
                json={"current_password": PASSWORD, "password": invalid},
            ).status_code
            == HTTPStatus.UNPROCESSABLE_ENTITY
        )
    changed = client.post(CHANGE, headers=first, json=payload)
    assert changed.status_code == HTTPStatus.OK
    assert changed.headers["Cache-Control"] == "no-store"
    new_session = authorization(changed.json()["access_token"])
    assert client.get("/auth/me", headers=new_session).status_code == HTTPStatus.OK
    for old in (first, second):
        assert (
            client.get("/auth/me", headers=old).status_code == HTTPStatus.UNAUTHORIZED
        )
        assert (
            client.post(CHANGE, headers=old, json=payload).status_code
            == HTTPStatus.UNAUTHORIZED
        )
    assert (
        client.post(LOGIN, json={"email": account, "password": PASSWORD}).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    assert login(client, account, NEW_PASSWORD)


def test_password_change_requires_completed_first_login(
    client: TestClient, db_engine: Engine, settings: Settings
) -> None:
    """Le compte provisoire passe par le parcours obligatoire."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session,
            settings,
            email=STUDENT,
            password=PASSWORD,
            role=UserRole.STUDENT,
            invited=True,
        )
    temporary = login(client, STUDENT, PASSWORD)
    result = client.post(
        CHANGE,
        headers=temporary,
        json={
            "current_password": PASSWORD,
            "password": NEW_PASSWORD,
        },
    )
    assert result.status_code == HTTPStatus.FORBIDDEN
    assert result.json()["code"] == "PASSWORD_CHANGE_REQUIRED"


def test_recovery_requests_are_generic_and_the_secret_is_hashed(
    client: TestClient,
    account: str,
    db_engine: Engine,
    settings: Settings,
    mail_outbox: list[EmailMessage],
) -> None:
    """Prévient la divulgation des comptes et limite les envois répétés."""
    disabled = "desactive@emsi-edu.ma"
    with Session(db_engine) as session, session.begin():
        disabled_id = create_local_account(
            session, settings, email=disabled, password=PASSWORD, role=UserRole.STUDENT
        )
        session.get_one(User, disabled_id).is_active = False
        session.add(User(email="microsoft@emsi-edu.ma", role=UserRole.STUDENT))
    for email in (UNKNOWN, disabled, "microsoft@emsi-edu.ma"):
        response = client.post(FORGOT, json={"email": email})
        assert response.status_code == HTTPStatus.ACCEPTED and not response.content
    assert not mail_outbox
    assert (
        client.post(FORGOT, json={"email": "externe@example.test"}).status_code
        == HTTPStatus.UNPROCESSABLE_ENTITY
    )
    result = client.post(FORGOT, json={"email": account.upper()})
    assert result.status_code == HTTPStatus.ACCEPTED and not result.content
    assert result.headers["Cache-Control"] == "no-store"
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    assert len(mail_outbox) == 1
    token = emailed_token(mail_outbox[0])
    assert len(token) == 43
    assert str(mail_outbox[0]["To"]) == account
    assert "30 minutes" in mail_outbox[0].get_content()
    assert "https://security.microsoft.com/quarantine" in mail_outbox[0].get_content()
    assert PASSWORD not in mail_outbox[0].get_content()
    with Session(db_engine) as session:
        stored = session.scalar(select(password_reset_requests.c.token_hash))
        assert stored == sha256(token.encode()).hexdigest() and stored != token


def test_reset_link_is_single_use_and_revokes_existing_sessions(
    client: TestClient,
    account: str,
    mail_outbox: list[EmailMessage],
) -> None:
    """Un lien valide permet de choisir un secret, une seule fois."""
    old_session = login(client, account, PASSWORD)
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    token = emailed_token(mail_outbox[0])
    assert (
        client.post(
            RESET, json={"token": "x" * 43, "password": NEW_PASSWORD}
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.post(RESET, json={"token": token, "password": PASSWORD}).status_code
        == HTTPStatus.UNPROCESSABLE_ENTITY
    )
    assert (
        client.post(RESET, json={"token": token, "password": "court"}).status_code
        == HTTPStatus.UNPROCESSABLE_ENTITY
    )
    result = client.post(RESET, json={"token": token, "password": NEW_PASSWORD})
    assert result.status_code == HTTPStatus.NO_CONTENT and not result.content
    assert (
        client.get("/auth/me", headers=old_session).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    assert (
        client.post(LOGIN, json={"email": account, "password": PASSWORD}).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    assert login(client, account, NEW_PASSWORD)
    assert (
        client.post(RESET, json={"token": token, "password": "Autre1234!"}).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_expiration_and_renewal_of_recovery_link(
    client: TestClient,
    account: str,
    db_engine: Engine,
    mail_outbox: list[EmailMessage],
) -> None:
    """Un lien expiré ou remplacé cesse de fonctionner."""
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    old_token = emailed_token(mail_outbox[0])
    expired = datetime.now(UTC) - timedelta(minutes=2)
    with Session(db_engine) as session, session.begin():
        session.execute(
            update(password_reset_requests).values(
                sent_at=expired,
                expires_at=expired,
            )
        )
    assert (
        client.post(
            RESET, json={"token": old_token, "password": NEW_PASSWORD}
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    second = emailed_token(mail_outbox[1])
    with Session(db_engine) as session, session.begin():
        session.execute(update(password_reset_requests).values(sent_at=expired))
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    newest = emailed_token(mail_outbox[2])
    assert second != newest
    assert (
        client.post(RESET, json={"token": second, "password": NEW_PASSWORD}).status_code
        == HTTPStatus.FORBIDDEN
    )
    assert (
        client.post(RESET, json={"token": newest, "password": NEW_PASSWORD}).status_code
        == HTTPStatus.NO_CONTENT
    )


def test_regular_password_change_invalidates_outstanding_recovery_link(
    client: TestClient,
    account: str,
    mail_outbox: list[EmailMessage],
) -> None:
    """Une modification volontaire rend un lien antérieur inutilisable."""
    headers = login(client, account, PASSWORD)
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    token = emailed_token(mail_outbox[0])
    assert (
        client.post(
            CHANGE,
            headers=headers,
            json={
                "current_password": PASSWORD,
                "password": NEW_PASSWORD,
            },
        ).status_code
        == HTTPStatus.OK
    )
    assert (
        client.post(RESET, json={"token": token, "password": "Autre1234!"}).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_failed_delivery_does_not_prevent_a_retry(
    client: TestClient,
    account: str,
    db_engine: Engine,
    mail_outbox: list[EmailMessage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une panne d’envoi annule la réservation sans divulguer le compte."""

    def refuse(_: Settings, __: EmailMessage) -> None:
        """Simule un relais indisponible."""
        raise registration_mail.mail_unavailable()

    with monkeypatch.context() as patch:
        patch.setattr(registration_mail, "send_mail", refuse)
        assert (
            client.post(FORGOT, json={"email": account}).status_code
            == HTTPStatus.ACCEPTED
        )
    with Session(db_engine) as session:
        assert session.scalar(select(password_reset_requests.c.user_id)) is None
    assert (
        client.post(FORGOT, json={"email": account}).status_code == HTTPStatus.ACCEPTED
    )
    assert len(mail_outbox) == 1


def test_invited_user_can_recover_temporary_password(
    client: TestClient,
    db_engine: Engine,
    settings: Settings,
    mail_outbox: list[EmailMessage],
) -> None:
    """Le lien reçu permet aussi de remplacer un mot de passe provisoire perdu."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session,
            settings,
            email=STUDENT,
            password=PASSWORD,
            role=UserRole.STUDENT,
            invited=True,
        )
    temporary = login(client, STUDENT, PASSWORD)
    assert (
        client.post(FORGOT, json={"email": STUDENT}).status_code == HTTPStatus.ACCEPTED
    )
    token = emailed_token(mail_outbox[0])
    assert (
        client.post(RESET, json={"token": token, "password": NEW_PASSWORD}).status_code
        == HTTPStatus.NO_CONTENT
    )
    assert (
        client.get("/auth/me", headers=temporary).status_code == HTTPStatus.UNAUTHORIZED
    )
    current = login(client, STUDENT, NEW_PASSWORD)
    profile = client.get("/auth/me", headers=current).json()
    assert profile["must_change_password"] is False
    assert client.get("/conversations", headers=current).status_code == HTTPStatus.OK
