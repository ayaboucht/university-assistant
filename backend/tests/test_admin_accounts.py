"""Tests de la gestion administrative des comptes académiques."""

from datetime import UTC, datetime
from email.message import EmailMessage
from http import HTTPStatus
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.local_accounts import create_local_account
from app.models import (
    Conversation,
    Document,
    Message,
    MessageRole,
    User,
    UserRole,
    account_access_requests,
)

USERS = "/admin/users"
LOGIN = "/auth/login"
ADMIN = "admin-gestion@emsi-edu.ma"
STUDENT = "etudiant-gestion@emsi-edu.ma"
OTHER = "invite-gestion@emsi-edu.ma"
PASSWORD = "Éc0le!42"


@pytest.fixture
def account_ids(db_engine: Engine, settings: Settings) -> dict[str, UUID]:
    """Prépare un administrateur et un étudiant académiques."""
    with Session(db_engine) as session, session.begin():
        return {
            email: create_local_account(
                session, settings, email=email, password=PASSWORD, role=role
            )
            for email, role in (
                (ADMIN, UserRole.ADMIN),
                (STUDENT, UserRole.STUDENT),
            )
        }


def login_headers(client: TestClient, email: str) -> dict[str, str]:
    """Fournit la session d’un compte de test."""
    response = client.post(LOGIN, json={"email": email, "password": PASSWORD})
    assert response.status_code == HTTPStatus.OK
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_list_and_create_accounts_are_reserved_to_admin(
    client: TestClient,
    account_ids: dict[str, UUID],
    mail_outbox: list[EmailMessage],
) -> None:
    """Présente les comptes académiques et les créations par invitation."""
    admin = login_headers(client, ADMIN)
    student = login_headers(client, STUDENT)
    assert client.get(USERS).status_code == HTTPStatus.UNAUTHORIZED
    assert client.get(USERS, headers=student).status_code == HTTPStatus.FORBIDDEN
    assert (
        client.post(USERS, json={"email": OTHER}).status_code == HTTPStatus.UNAUTHORIZED
    )
    assert (
        client.post(USERS, headers=student, json={"email": OTHER}).status_code
        == HTTPStatus.FORBIDDEN
    )
    client.post("/auth/dev-login", json={"role": "student"})
    response = client.get(USERS, headers=admin)
    assert response.status_code == HTTPStatus.OK
    assert response.headers["Cache-Control"] == "no-store"
    rows = response.json()
    assert {row["email"] for row in rows} == set(account_ids)
    assert next(row for row in rows if row["email"] == ADMIN)["is_super_admin"]
    assert all(row["is_active"] and not row["created_by_invitation"] for row in rows)
    assert all("password_hash" not in row for row in rows)

    created = client.post(USERS, headers=admin, json={"email": OTHER})
    assert created.status_code == HTTPStatus.CREATED
    assert len(mail_outbox) == 1
    invited = next(
        row for row in client.get(USERS, headers=admin).json() if row["email"] == OTHER
    )
    assert invited["id"] == created.json()["id"]
    assert invited["created_by_invitation"] and invited["must_change_password"]
    assert invited["can_resend_credentials"]
    assert invited["last_login_at"] is None


def test_role_and_activation_updates_apply_to_existing_sessions(
    client: TestClient, account_ids: dict[str, UUID]
) -> None:
    """Les modifications de rôle et d’accès s’appliquent dans les dépendances."""
    endpoint = f"{USERS}/{account_ids[STUDENT]}"
    admin = login_headers(client, ADMIN)
    student = login_headers(client, STUDENT)
    assert client.patch(endpoint, json={"role": "admin"}).status_code == (
        HTTPStatus.UNAUTHORIZED
    )
    assert (
        client.patch(endpoint, headers=student, json={"role": "admin"}).status_code
        == HTTPStatus.FORBIDDEN
    )
    for invalid in ({}, {"role": None}, {"role": "other"}, {"email": OTHER}):
        assert client.patch(endpoint, headers=admin, json=invalid).status_code == (
            HTTPStatus.UNPROCESSABLE_ENTITY
        )
    assert (
        client.patch(
            f"{USERS}/{uuid4()}", headers=admin, json={"is_active": False}
        ).status_code
        == HTTPStatus.NOT_FOUND
    )

    promoted = client.patch(endpoint, headers=admin, json={"role": "admin"})
    assert promoted.status_code == HTTPStatus.OK
    assert promoted.json()["role"] == "admin"
    assert client.get("/documents", headers=student).status_code == HTTPStatus.OK
    demoted = client.patch(endpoint, headers=admin, json={"role": "student"})
    assert demoted.json()["role"] == "student"
    assert client.get("/documents", headers=student).status_code == HTTPStatus.FORBIDDEN

    disabled = client.patch(endpoint, headers=admin, json={"is_active": False})
    assert disabled.status_code == HTTPStatus.OK and not disabled.json()["is_active"]
    blocked = client.get("/auth/me", headers=student)
    assert blocked.status_code == HTTPStatus.FORBIDDEN
    assert blocked.json()["code"] == "ACCOUNT_INACTIVE"
    assert (
        client.post(LOGIN, json={"email": STUDENT, "password": PASSWORD}).status_code
        == HTTPStatus.UNAUTHORIZED
    )
    listed = next(
        row
        for row in client.get(USERS, headers=admin).json()
        if row["email"] == STUDENT
    )
    assert listed["is_active"] is False
    enabled = client.patch(endpoint, headers=admin, json={"is_active": True})
    assert enabled.status_code == HTTPStatus.OK and enabled.json()["is_active"]
    assert login_headers(client, STUDENT)


def test_self_and_super_admin_are_protected(
    client: TestClient, account_ids: dict[str, UUID]
) -> None:
    """Empêche la perte du dernier administrateur utilisable en production."""
    target = f"{USERS}/{account_ids[ADMIN]}"
    admin = login_headers(client, ADMIN)
    for changes in ({"role": "student"}, {"is_active": False}):
        self_update = client.patch(target, headers=admin, json=changes)
        assert self_update.status_code == HTTPStatus.CONFLICT
        assert self_update.json()["code"] == "SELF_ACCOUNT_PROTECTED"
    assert (
        client.delete(target, headers=admin).json()["code"] == "SELF_ACCOUNT_PROTECTED"
    )

    dev = client.post("/auth/dev-login", json={"role": "admin"})
    dev_admin = {"Authorization": f"Bearer {dev.json()['access_token']}"}
    for changes in ({"role": "student"}, {"is_active": False}):
        result = client.patch(target, headers=dev_admin, json=changes)
        assert result.status_code == HTTPStatus.CONFLICT
        assert result.json()["code"] == "SUPER_ADMIN_PROTECTED"
    assert (
        client.delete(target, headers=dev_admin).json()["code"]
        == "SUPER_ADMIN_PROTECTED"
    )


def test_ordinary_admin_manages_students_but_not_admin_roles(
    client: TestClient,
    account_ids: dict[str, UUID],
    db_engine: Engine,
    settings: Settings,
    mail_outbox: list[EmailMessage],
) -> None:
    """Préserve la hiérarchie entre le premier admin et les autres administrateurs."""
    ordinary_email = "admin-ordinaire@emsi-edu.ma"
    with Session(db_engine) as session, session.begin():
        ordinary_id = create_local_account(
            session,
            settings,
            email=ordinary_email,
            password=PASSWORD,
            role=UserRole.ADMIN,
        )
    super_admin = login_headers(client, ADMIN)
    ordinary_admin = login_headers(client, ordinary_email)
    assert client.get("/auth/me", headers=super_admin).json()["is_super_admin"]
    assert not client.get("/auth/me", headers=ordinary_admin).json()["is_super_admin"]
    rows = client.get(USERS, headers=ordinary_admin).json()
    assert sum(row["is_super_admin"] for row in rows) == 1
    student_path = f"{USERS}/{account_ids[STUDENT]}"
    assert (
        client.patch(
            student_path, headers=ordinary_admin, json={"role": "admin"}
        ).json()["code"]
        == "SUPER_ADMIN_REQUIRED"
    )
    assert (
        client.patch(
            student_path, headers=ordinary_admin, json={"is_active": False}
        ).status_code
        == HTTPStatus.OK
    )
    assert (
        client.patch(
            student_path, headers=ordinary_admin, json={"is_active": True}
        ).status_code
        == HTTPStatus.OK
    )

    pending = client.post(
        USERS, headers=super_admin, json={"email": OTHER, "role": "admin"}
    )
    assert pending.status_code == HTTPStatus.CREATED
    pending_path = f"{USERS}/{pending.json()['id']}"
    assert (
        client.patch(
            pending_path, headers=ordinary_admin, json={"is_active": False}
        ).json()["code"]
        == "SUPER_ADMIN_REQUIRED"
    )
    assert (
        client.delete(pending_path, headers=ordinary_admin).json()["code"]
        == "SUPER_ADMIN_REQUIRED"
    )
    assert (
        client.post(
            f"{USERS}/invitations/resend", headers=ordinary_admin, json={"email": OTHER}
        ).json()["code"]
        == "SUPER_ADMIN_REQUIRED"
    )
    assert (
        client.post(
            f"{USERS}/invitations/resend", headers=super_admin, json={"email": OTHER}
        ).status_code
        == HTTPStatus.OK
    )
    assert len(mail_outbox) == 2

    ordinary_path = f"{USERS}/{ordinary_id}"
    assert (
        client.patch(
            ordinary_path, headers=super_admin, json={"role": "student"}
        ).status_code
        == HTTPStatus.OK
    )
    assert client.get(USERS, headers=ordinary_admin).status_code == HTTPStatus.FORBIDDEN


def test_delete_account_removes_private_history_and_revokes_access(
    client: TestClient,
    account_ids: dict[str, UUID],
    db_engine: Engine,
) -> None:
    """Efface le compte et ses conversations sans exposer ni toucher aux autres."""
    admin = login_headers(client, ADMIN)
    student = login_headers(client, STUDENT)
    user_id = account_ids[STUDENT]
    endpoint = f"{USERS}/{user_id}"
    assert client.delete(endpoint).status_code == HTTPStatus.UNAUTHORIZED
    assert client.delete(endpoint, headers=student).status_code == HTTPStatus.FORBIDDEN
    assert client.delete(f"{USERS}/{uuid4()}", headers=admin).status_code == (
        HTTPStatus.NOT_FOUND
    )
    with Session(db_engine) as session, session.begin():
        conversation = Conversation(user_id=user_id, title="Conversation privée")
        session.add(conversation)
        session.flush()
        conversation_id = conversation.id
        session.add(
            Message(
                conversation_id=conversation_id,
                role=MessageRole.USER,
                content="Question privée",
                sources=[],
            )
        )
        other = Conversation(user_id=account_ids[ADMIN], title="Autre conversation")
        session.add(other)
        session.execute(
            insert(account_access_requests).values(
                email=STUDENT, requested_at=datetime.now(UTC)
            )
        )

    deleted = client.delete(endpoint, headers=admin)
    assert deleted.status_code == HTTPStatus.NO_CONTENT and not deleted.content
    assert (
        client.get("/auth/me", headers=student).status_code == HTTPStatus.UNAUTHORIZED
    )
    with Session(db_engine) as session:
        assert session.get(User, user_id) is None
        assert session.get(Conversation, conversation_id) is None
        assert (
            session.scalar(
                select(Message.id).where(Message.conversation_id == conversation_id)
            )
            is None
        )
        assert (
            session.scalar(
                select(Conversation.id).where(
                    Conversation.user_id == account_ids[ADMIN]
                )
            )
            is not None
        )
        assert (
            session.scalar(
                select(account_access_requests.c.email).where(
                    account_access_requests.c.email == STUDENT
                )
            )
            is None
        )
    assert all(
        row["id"] != str(user_id) for row in client.get(USERS, headers=admin).json()
    )


def test_imported_documents_are_preserved_when_account_is_managed(
    client: TestClient, account_ids: dict[str, UUID], db_engine: Engine
) -> None:
    """Permet la désactivation d’un déposant tout en préservant le corpus."""
    user_id = account_ids[STUDENT]
    admin = login_headers(client, ADMIN)
    with Session(db_engine) as session, session.begin():
        document = Document(
            filename="reglement.txt", sha256="a" * 64, uploaded_by=user_id
        )
        session.add(document)
        session.flush()
        document_id = document.id
    endpoint = f"{USERS}/{user_id}"
    result = client.delete(endpoint, headers=admin)
    assert result.status_code == HTTPStatus.CONFLICT
    assert result.json()["code"] == "ACCOUNT_HAS_DOCUMENTS"
    assert (
        client.patch(endpoint, headers=admin, json={"is_active": False}).status_code
        == HTTPStatus.OK
    )
    with Session(db_engine) as session:
        assert session.get(Document, document_id) is not None
        user = session.get(User, user_id)
        assert user is not None and not user.is_active
