"""Vérifie l’inscription autonome et l’élévation contrôlée des rôles."""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from email.headerregistry import Address
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app import registration
from app.config import Settings
from app.models import User, student_registration_codes
from app.registration_mail import mail_unavailable

EMAIL_CODE = "/auth/register/code"
REGISTER = "/auth/register"
PROMOTE = "/admin/users/promotions"
STUDENT = "nouvelle-etudiante@emsi-edu.ma"
OTHER = "autre-etudiante@emsi-edu.ma"
ACADEMIC_ADMIN = "responsable-assistant@emsi-edu.ma"
PASSWORD = "Éc0le!42"


@pytest.fixture
def outbox(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, str]]:
    """Simule un relais SMTP sans envoyer de messages à l’extérieur."""
    settings.smtp_host = "relay.example.test"
    settings.smtp_from = "assistant@example.test"
    messages: list[tuple[str, str]] = []

    def capture(_: Settings, sender: Address, recipient: Address, code: str) -> None:
        """Mémorise une livraison dans la boîte simulée."""
        assert sender.addr_spec == "assistant@example.test"
        messages.append((recipient.addr_spec, code))

    monkeypatch.setattr(registration, "send_registration_code", capture)
    return messages


@pytest.fixture
def signup(
    client: TestClient, outbox: list[tuple[str, str]]
) -> Callable[[str], dict[str, str]]:
    """Prépare les identifiants et le code reçu à l’adresse demandée."""

    def make_payload(email: str) -> dict[str, str]:
        """Demande le code et lit le dernier courrier simulé."""
        response = client.post(EMAIL_CODE, json={"email": email})
        assert response.status_code == HTTPStatus.ACCEPTED and not response.content
        assert outbox[-1][0] == email.lower()
        return {"email": email, "password": PASSWORD, "code": outbox[-1][1]}

    return make_payload


def authorization(response_token: str) -> dict[str, str]:
    """Retourne l’en-tête d’autorisation pour le jeton fourni."""
    return {"Authorization": f"Bearer {response_token}"}


def test_verified_academic_address_can_register_without_an_admin(
    client: TestClient,
    db_engine: Engine,
    signup: Callable[[str], dict[str, str]],
) -> None:
    """L’étudiante doit prouver que la boîte lui appartient avant de se connecter."""
    payload = signup(STUDENT.upper())
    with Session(db_engine) as session:
        assert session.scalar(select(User.id)) is None
        stored = session.scalar(select(student_registration_codes.c.code_hash))
        assert stored is not None and stored != payload["code"]
    assert client.post(REGISTER, json={**payload, "email": OTHER}).status_code == (
        HTTPStatus.FORBIDDEN
    )
    assert client.post(REGISTER, json={**payload, "role": "admin"}).status_code == (
        HTTPStatus.UNPROCESSABLE_ENTITY
    )
    response = client.post(REGISTER, json=payload)
    assert response.status_code == HTTPStatus.CREATED
    headers = authorization(response.json()["access_token"])
    profile = client.get("/auth/me", headers=headers).json()
    assert (profile["email"], profile["role"]) == (STUDENT, "student")
    assert client.get("/documents", headers=headers).status_code == HTTPStatus.FORBIDDEN
    assert client.post(REGISTER, json=payload).status_code == HTTPStatus.FORBIDDEN


def test_configured_admin_requires_the_code_sent_to_their_own_mailbox(
    client: TestClient,
    settings: Settings,
    signup: Callable[[str], dict[str, str]],
) -> None:
    """Le premier admin est créé avec l’adresse approuvée et vérifiée."""
    settings.env = "prod"
    settings.admin_emails = f" {OTHER}, {ACADEMIC_ADMIN.upper()} "
    student = signup(STUDENT)
    wrong_code = client.post(REGISTER, json={**student, "email": ACADEMIC_ADMIN})
    assert wrong_code.status_code == HTTPStatus.FORBIDDEN

    for email, expected_role, access in (
        (STUDENT, "student", HTTPStatus.FORBIDDEN),
        (ACADEMIC_ADMIN, "admin", HTTPStatus.OK),
    ):
        payload = student if email == STUDENT else signup(email)
        result = client.post(REGISTER, json=payload)
        assert result.status_code == HTTPStatus.CREATED
        headers = authorization(result.json()["access_token"])
        profile = client.get("/auth/me", headers=headers).json()
        assert (profile["email"], profile["role"]) == (email, expected_role)
        assert client.get("/documents", headers=headers).status_code == access


def test_send_frequency_and_expiration(
    client: TestClient,
    db_engine: Engine,
    signup: Callable[[str], dict[str, str]],
    outbox: list[tuple[str, str]],
) -> None:
    """Un renvoi trop rapproché ne remplace pas le code déjà envoyé."""
    payload = signup(STUDENT)
    response = client.post(EMAIL_CODE, json={"email": STUDENT.upper()})
    assert response.status_code == HTTPStatus.ACCEPTED and len(outbox) == 1
    past = datetime.now(UTC) - timedelta(minutes=20)
    with Session(db_engine) as session, session.begin():
        session.execute(
            update(student_registration_codes).values(sent_at=past, expires_at=past)
        )
    assert client.post(REGISTER, json=payload).status_code == HTTPStatus.FORBIDDEN
    renewed = signup(STUDENT)
    assert len(outbox) == 2 and payload["code"] != renewed["code"]
    assert client.post(REGISTER, json=renewed).status_code == HTTPStatus.CREATED
    assert (
        client.post(EMAIL_CODE, json={"email": STUDENT}).status_code
        == HTTPStatus.ACCEPTED
    )
    assert len(outbox) == 2


def test_only_academic_mailboxes_are_accepted(
    client: TestClient, outbox: list[tuple[str, str]]
) -> None:
    """Refuse un domaine externe et une adresse composée comme une liste."""
    for address in ("student@example.test", "first,second@emsi-edu.ma"):
        response = client.post(EMAIL_CODE, json={"email": address})
        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert not outbox


def test_mail_unavailable_surfaces_a_controlled_error(client: TestClient) -> None:
    """Indique que le relais n’est pas configuré."""
    response = client.post(EMAIL_CODE, json={"email": STUDENT})
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json()["code"] == "REGISTRATION_MAIL_UNAVAILABLE"


def test_failed_delivery_can_be_retried(
    client: TestClient,
    outbox: list[tuple[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Restaure la possibilité de demander un code si le relais a refusé l’envoi."""

    def fail(*_: object) -> None:
        """Simule une panne avant la livraison."""
        raise mail_unavailable()

    with monkeypatch.context() as temporary:
        temporary.setattr(registration, "send_registration_code", fail)
        assert client.post(EMAIL_CODE, json={"email": STUDENT}).status_code == (
            HTTPStatus.SERVICE_UNAVAILABLE
        )
    assert client.post(EMAIL_CODE, json={"email": STUDENT}).status_code == (
        HTTPStatus.ACCEPTED
    )
    assert len(outbox) == 1


def test_an_admin_can_promote_a_verified_account(
    client: TestClient, signup: Callable[[str], dict[str, str]]
) -> None:
    """Plusieurs comptes peuvent être admins et les étudiants ne peuvent se promouvoir."""
    student = client.post(REGISTER, json=signup(STUDENT))
    student_headers = authorization(student.json()["access_token"])
    target = {"email": STUDENT}
    assert client.post(PROMOTE, json=target).status_code == HTTPStatus.UNAUTHORIZED
    assert client.post(PROMOTE, headers=student_headers, json=target).status_code == (
        HTTPStatus.FORBIDDEN
    )
    admin = client.post("/auth/dev-login", json={"role": "admin"})
    admin_headers = authorization(admin.json()["access_token"])
    assert client.post(
        PROMOTE, headers=admin_headers, json={"email": OTHER}
    ).status_code == (HTTPStatus.NOT_FOUND)
    promoted = client.post(PROMOTE, headers=admin_headers, json=target)
    assert promoted.status_code == HTTPStatus.OK and promoted.json()["role"] == "admin"
    assert client.get("/documents", headers=admin_headers).status_code == HTTPStatus.OK
    assert (
        client.get("/documents", headers=student_headers).status_code == HTTPStatus.OK
    )
