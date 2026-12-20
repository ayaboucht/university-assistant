"""Teste la création des comptes et la première connexion."""

from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from http import HTTPStatus

import pytest
from fastapi.testclient import TestClient
from pydantic import AnyHttpUrl
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app import registration_mail
from app.config import Settings
from app.local_accounts import create_local_account
from app.models import User, UserRole
from app.passwords import verify_password

INVITE = "/admin/users/invitations"
RESEND = f"{INVITE}/resend"
HISTORY = f"{INVITE}/accepted"
PROMOTE = "/admin/users/promotions"
LOGIN = "/auth/login"
CHANGE_PASSWORD = "/auth/change-password"
ADMIN = "responsable@emsi-edu.ma"
STUDENT = "etudiante@emsi-edu.ma"
OTHER = "deleguee@emsi-edu.ma"
PASSWORD = "Éc0le!42"


def headers(token: str) -> dict[str, str]:
    """Construit l’autorisation pour une session."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(
    client: TestClient, settings: Settings, db_engine: Engine
) -> dict[str, str]:
    """Prépare le premier administrateur via la création locale."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session, settings, email=ADMIN, password=PASSWORD, role=UserRole.ADMIN
        )
    login = client.post(LOGIN, json={"email": ADMIN, "password": PASSWORD})
    assert login.status_code == HTTPStatus.OK
    return headers(login.json()["access_token"])


def emailed_password(message: EmailMessage) -> str:
    """Extrait le mot de passe provisoire du message de test."""
    prefix = "Mot de passe provisoire : "
    return next(
        line.removeprefix(prefix)
        for line in message.get_content().splitlines()
        if line.startswith(prefix)
    )


def test_invitation_creates_a_student_and_history_immediately(
    client: TestClient,
    db_engine: Engine,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """Les identifiants arrivent à l’étudiant et seul le hachage est conservé."""
    assert client.get(HISTORY, headers=admin_headers).json() == []
    result = client.post(INVITE, headers=admin_headers, json={"email": STUDENT.upper()})
    assert result.status_code == HTTPStatus.CREATED
    assert result.headers["Cache-Control"] == "no-store"
    data = result.json()
    assert (data["email"], data["role"]) == (STUDENT, "student")
    assert set(data) == {"id", "email", "role", "created_at", "can_resend_credentials"}
    assert data["can_resend_credentials"] is True
    (message,) = mail_outbox
    assert message["To"] == STUDENT
    assert STUDENT in message.get_content()
    assert "127.0.0.1" not in message.get_content()
    assert "localhost" not in message.get_content()
    assert "https://security.microsoft.com/quarantine" in message.get_content()
    temporary = emailed_password(message)
    assert temporary not in result.text

    with Session(db_engine) as session:
        user = session.scalar(select(User).where(User.email == STUDENT))
        assert user is not None
        assert user.must_change_password and user.created_by_invitation
        assert user.password_hash != temporary
        assert verify_password(temporary, user.password_hash)

    history = client.get(HISTORY, headers=admin_headers)
    assert history.status_code == HTTPStatus.OK
    assert history.json() == [data]
    timestamp = datetime.fromisoformat(data["created_at"])
    assert timestamp.replace(tzinfo=UTC) > datetime.now(UTC) - timedelta(minutes=1)
    assert client.post(
        INVITE, headers=admin_headers, json={"email": STUDENT}
    ).status_code == (HTTPStatus.CONFLICT)
    assert len(mail_outbox) == 1


def test_public_login_url_can_be_included_in_credentials(
    client: TestClient,
    settings: Settings,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """Un lien HTTPS accessible peut accompagner les identifiants."""
    settings.frontend_url = AnyHttpUrl("https://assistant.example.test")
    result = client.post(INVITE, headers=admin_headers, json={"email": OTHER})
    assert result.status_code == HTTPStatus.CREATED
    assert "https://assistant.example.test/login" in mail_outbox[0].get_content()


def test_resending_replaces_unclaimed_credentials_and_preserves_history(
    client: TestClient,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """Renouvelle uniquement les identifiants du compte invité."""
    created = client.post(INVITE, headers=admin_headers, json={"email": STUDENT})
    assert created.status_code == HTTPStatus.CREATED
    old_password = emailed_password(mail_outbox[0])
    resent = client.post(RESEND, headers=admin_headers, json={"email": STUDENT})
    assert resent.status_code == HTTPStatus.OK
    assert resent.json() == created.json()
    assert resent.headers["Cache-Control"] == "no-store"
    assert len(mail_outbox) == 2 and mail_outbox[1]["To"] == STUDENT
    new_password = emailed_password(mail_outbox[1])
    assert new_password != old_password
    assert client.get(HISTORY, headers=admin_headers).json() == [created.json()]
    assert (
        client.post(
            LOGIN, json={"email": STUDENT, "password": old_password}
        ).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    assert (
        client.post(
            LOGIN, json={"email": STUDENT, "password": new_password}
        ).status_code
        == HTTPStatus.OK
    )
    history = client.get(HISTORY, headers=admin_headers).json()
    assert history[0]["can_resend_credentials"] is False
    refused = client.post(RESEND, headers=admin_headers, json={"email": STUDENT})
    assert refused.status_code == HTTPStatus.CONFLICT
    assert len(mail_outbox) == 2


def test_failed_resend_preserves_previous_credentials(
    client: TestClient,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une panne ne rend pas le compte déjà invité inutilisable."""
    assert (
        client.post(INVITE, headers=admin_headers, json={"email": STUDENT}).status_code
        == HTTPStatus.CREATED
    )
    old_password = emailed_password(mail_outbox[0])

    def refuse(_: Settings, __: EmailMessage) -> None:
        """Simule une panne avant la transmission."""
        raise registration_mail.mail_unavailable()

    with monkeypatch.context() as patch:
        patch.setattr(registration_mail, "send_mail", refuse)
        failed = client.post(RESEND, headers=admin_headers, json={"email": STUDENT})
        assert failed.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert (
        client.post(
            LOGIN, json={"email": STUDENT, "password": old_password}
        ).status_code
        == HTTPStatus.OK
    )
    assert len(mail_outbox) == 1


def test_first_login_requires_password_change_and_revokes_provisional_sessions(
    client: TestClient,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """Le mot de passe provisoire permet uniquement de choisir son remplaçant."""
    assert (
        client.post(INVITE, headers=admin_headers, json={"email": STUDENT}).status_code
        == HTTPStatus.CREATED
    )
    temporary = emailed_password(mail_outbox[0])
    credentials = {"email": STUDENT, "password": temporary}
    login = client.post(LOGIN, json=credentials)
    restricted = headers(login.json()["access_token"])
    other_login = client.post(LOGIN, json=credentials)
    other_restricted = headers(other_login.json()["access_token"])
    assert login.status_code == HTTPStatus.OK
    assert client.get("/auth/me", headers=restricted).json()["must_change_password"]
    for route in ("/conversations", "/documents", HISTORY):
        refused = client.get(route, headers=restricted)
        assert refused.status_code == HTTPStatus.FORBIDDEN
        assert refused.json()["code"] == "PASSWORD_CHANGE_REQUIRED"
    assert (
        client.post(
            "/conversations", headers=restricted, json={"title": "Cours"}
        ).status_code
        == HTTPStatus.FORBIDDEN
    )
    for invalid in (temporary, "court", " " * 8):
        assert (
            client.post(
                CHANGE_PASSWORD, headers=restricted, json={"password": invalid}
            ).status_code
            == HTTPStatus.UNPROCESSABLE_ENTITY
        )
    assert (
        client.post(CHANGE_PASSWORD, json={"password": PASSWORD}).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    changed = client.post(
        CHANGE_PASSWORD, headers=restricted, json={"password": PASSWORD}
    )
    assert changed.status_code == HTTPStatus.OK
    regular = headers(changed.json()["access_token"])
    assert (
        client.get("/auth/me", headers=regular).json()["must_change_password"] is False
    )
    assert client.get("/conversations", headers=regular).status_code == HTTPStatus.OK
    assert client.get("/documents", headers=regular).status_code == HTTPStatus.FORBIDDEN
    for old in (restricted, other_restricted):
        assert (
            client.get("/auth/me", headers=old).status_code == HTTPStatus.UNAUTHORIZED
        )
        assert (
            client.get("/conversations", headers=old).status_code
            == HTTPStatus.UNAUTHORIZED
        )
        assert (
            client.post(
                CHANGE_PASSWORD, headers=old, json={"password": "Autre1234"}
            ).status_code
            == HTTPStatus.UNAUTHORIZED
        )
    assert client.post(LOGIN, json=credentials).status_code == HTTPStatus.UNAUTHORIZED
    assert (
        client.post(LOGIN, json={"email": STUDENT, "password": PASSWORD}).status_code
        == HTTPStatus.OK
    )
    assert (
        client.post(
            CHANGE_PASSWORD, headers=regular, json={"password": "Autre1234"}
        ).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_only_admin_can_invite_and_promote(
    client: TestClient,
    admin_headers: dict[str, str],
    db_engine: Engine,
    settings: Settings,
    mail_outbox: list[EmailMessage],
) -> None:
    """Contrôle l’accès et l’attribution du rôle étudiant puis administrateur."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session, settings, email=STUDENT, password=PASSWORD, role=UserRole.STUDENT
        )
    login = client.post(LOGIN, json={"email": STUDENT, "password": PASSWORD})
    student_headers = headers(login.json()["access_token"])
    for route in (INVITE, PROMOTE, RESEND):
        assert (
            client.post(route, json={"email": OTHER}).status_code
            == HTTPStatus.UNAUTHORIZED
        )
        assert (
            client.post(
                route, headers=student_headers, json={"email": OTHER}
            ).status_code
            == HTTPStatus.FORBIDDEN
        )
    assert client.get(HISTORY).status_code == HTTPStatus.UNAUTHORIZED
    assert (
        client.get(HISTORY, headers=student_headers).status_code == HTTPStatus.FORBIDDEN
    )
    for invalid in (
        {"email": "personne@example.test"},
        {"email": OTHER, "role": "super_admin"},
    ):
        assert (
            client.post(INVITE, headers=admin_headers, json=invalid).status_code
            == HTTPStatus.UNPROCESSABLE_ENTITY
        )
    assert not mail_outbox
    assert (
        client.post(RESEND, headers=admin_headers, json={"email": OTHER}).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.post(RESEND, headers=admin_headers, json={"email": STUDENT}).status_code
        == HTTPStatus.CONFLICT
    )

    assert (
        client.post(PROMOTE, headers=admin_headers, json={"email": OTHER}).status_code
        == HTTPStatus.NOT_FOUND
    )
    promoted = client.post(PROMOTE, headers=admin_headers, json={"email": STUDENT})
    assert promoted.status_code == HTTPStatus.OK and promoted.json()["role"] == "admin"
    assert (
        client.get("/documents", headers=student_headers).status_code == HTTPStatus.OK
    )


def test_super_admin_can_invite_admin_without_access_request(
    client: TestClient,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """Le super administrateur crée un compte admin directement par invitation."""
    assert client.get("/auth/me", headers=admin_headers).json()["is_super_admin"]
    result = client.post(
        INVITE, headers=admin_headers, json={"email": OTHER, "role": "admin"}
    )
    assert result.status_code == HTTPStatus.CREATED
    assert result.json()["role"] == "admin"
    assert len(mail_outbox) == 1 and mail_outbox[0]["To"] == OTHER
    assert "Rôle : Administrateur" in mail_outbox[0].get_content()
    temporary = emailed_password(mail_outbox[0])
    login = client.post(LOGIN, json={"email": OTHER, "password": temporary})
    invited = headers(login.json()["access_token"])
    profile = client.get("/auth/me", headers=invited).json()
    assert profile["role"] == "admin"
    assert profile["must_change_password"]
    assert not profile["is_super_admin"]
    assert client.get("/documents", headers=invited).status_code == HTTPStatus.FORBIDDEN
    changed = client.post(CHANGE_PASSWORD, headers=invited, json={"password": PASSWORD})
    assert changed.status_code == HTTPStatus.OK
    regular = headers(changed.json()["access_token"])
    assert client.get("/documents", headers=regular).status_code == HTTPStatus.OK
    assert (
        client.post(
            INVITE, headers=regular, json={"email": STUDENT, "role": "admin"}
        ).json()["code"]
        == "SUPER_ADMIN_REQUIRED"
    )
    assert (
        client.post(
            INVITE, headers=regular, json={"email": STUDENT, "role": "student"}
        ).status_code
        == HTTPStatus.CREATED
    )
    assert "Rôle : Étudiant" in mail_outbox[-1].get_content()
    assert (
        client.post(PROMOTE, headers=regular, json={"email": STUDENT}).status_code
        == HTTPStatus.FORBIDDEN
    )


def test_failed_invitation_can_be_retried(
    client: TestClient,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
    db_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Une panne SMTP ne crée pas de compte inutilisable."""

    def refuse(_: Settings, __: EmailMessage) -> None:
        """Simule un relais qui refuse la livraison."""
        raise registration_mail.mail_unavailable()

    with monkeypatch.context() as temporary:
        temporary.setattr(registration_mail, "send_mail", refuse)
        failed = client.post(INVITE, headers=admin_headers, json={"email": STUDENT})
        assert failed.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    with Session(db_engine) as session:
        assert session.scalar(select(User.id).where(User.email == STUDENT)) is None
    assert client.get(HISTORY, headers=admin_headers).json() == []
    assert (
        client.post(INVITE, headers=admin_headers, json={"email": STUDENT}).status_code
        == HTTPStatus.CREATED
    )
    assert len(mail_outbox) == 1
