"""Vérifie le formulaire public de demande d’accès."""

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app import registration_mail
from app.config import Settings
from app.local_accounts import create_local_account
from app.models import User, UserRole, account_access_requests

ACCESS_REQUEST = "/auth/access-requests"
STUDENT = "nouvelle-etudiante@emsi-edu.ma"
PASSWORD = "Éc0le!42"


def test_access_request_notifies_application_without_provisioning(
    client: TestClient, db_engine: Engine, mail_outbox: list[EmailMessage]
) -> None:
    """Le Gmail de l’application reçoit la demande et aucun compte n’est créé."""
    response = client.post(ACCESS_REQUEST, json={"email": STUDENT.upper()})
    assert response.status_code == HTTPStatus.ACCEPTED
    assert not response.content
    assert response.headers["Cache-Control"] == "no-store"
    (message,) = mail_outbox
    assert message["From"] == message["To"] == "assistant@example.test"
    assert message["Reply-To"] == STUDENT
    assert STUDENT in message.get_content()
    assert "Envoyer les coordonnées" in message.get_content()
    with Session(db_engine) as session:
        assert session.scalar(select(User.id)) is None
        assert session.scalar(select(account_access_requests.c.email)) == STUDENT
    assert (
        client.post(
            "/auth/login", json={"email": STUDENT, "password": PASSWORD}
        ).status_code
        == HTTPStatus.UNAUTHORIZED
    )


def test_requests_are_limited_per_address(
    client: TestClient, db_engine: Engine, mail_outbox: list[EmailMessage]
) -> None:
    """Les demandes rapprochées sont regroupées même si la casse varie."""
    for address in (STUDENT, STUDENT.upper()):
        assert (
            client.post(ACCESS_REQUEST, json={"email": address}).status_code
            == HTTPStatus.ACCEPTED
        )
    assert len(mail_outbox) == 1
    with Session(db_engine) as session, session.begin():
        session.execute(
            update(account_access_requests).values(
                requested_at=datetime.now(UTC) - timedelta(minutes=6)
            )
        )
    assert (
        client.post(ACCESS_REQUEST, json={"email": STUDENT}).status_code
        == HTTPStatus.ACCEPTED
    )
    assert len(mail_outbox) == 2


def test_only_academic_single_addresses_and_no_role_are_accepted(
    client: TestClient, mail_outbox: list[EmailMessage]
) -> None:
    """Refuse les domaines externes, les listes et les rôles imposés."""
    for payload in (
        {"email": "student@example.test"},
        {"email": "first,second@emsi-edu.ma"},
        {"email": STUDENT, "role": "admin"},
    ):
        assert (
            client.post(ACCESS_REQUEST, json=payload).status_code
            == HTTPStatus.UNPROCESSABLE_ENTITY
        )
    assert not mail_outbox


def test_existing_account_does_not_trigger_new_request(
    client: TestClient,
    db_engine: Engine,
    settings: Settings,
    mail_outbox: list[EmailMessage],
) -> None:
    """Un utilisateur inscrit conserve son compte et ses identifiants."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session, settings, email=STUDENT, password=PASSWORD, role=UserRole.STUDENT
        )
    assert (
        client.post(ACCESS_REQUEST, json={"email": STUDENT}).status_code
        == HTTPStatus.ACCEPTED
    )
    assert not mail_outbox


def test_mail_unavailable_uses_controlled_error(client: TestClient) -> None:
    """Signale que le relais est indisponible."""
    failed = client.post(ACCESS_REQUEST, json={"email": STUDENT})
    assert failed.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert failed.json()["code"] == "REGISTRATION_MAIL_UNAVAILABLE"


def test_failed_delivery_can_be_retried(
    client: TestClient, mail_outbox: list[EmailMessage], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une panne SMTP n’empêche pas de transmettre la demande à nouveau."""

    def fail(_: Settings, __: EmailMessage) -> None:
        """Simule une panne avant l’envoi."""
        raise registration_mail.mail_unavailable()

    with monkeypatch.context() as temporary:
        temporary.setattr(registration_mail, "send_mail", fail)
        assert (
            client.post(ACCESS_REQUEST, json={"email": STUDENT}).status_code
            == HTTPStatus.SERVICE_UNAVAILABLE
        )
    assert (
        client.post(ACCESS_REQUEST, json={"email": STUDENT}).status_code
        == HTTPStatus.ACCEPTED
    )
    assert len(mail_outbox) == 1


def test_previous_code_routes_are_removed(client: TestClient) -> None:
    """Les anciens formulaires ne permettent plus de créer un compte."""
    for path in ("/auth/register/code", "/auth/register"):
        assert (
            client.post(path, json={"email": STUDENT}).status_code
            == HTTPStatus.NOT_FOUND
        )
