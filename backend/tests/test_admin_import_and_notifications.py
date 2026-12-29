"""Tests pour l’import Excel en masse et les notifications de demandes d’accès."""

from email.message import EmailMessage
from http import HTTPStatus
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.local_accounts import create_local_account
from app.models import User, UserRole

LOGIN = "/auth/login"
ACCESS_REQUEST = "/auth/access-requests"
ACCESS_REQUESTS_ADMIN = "/admin/users/access-requests"
INVITE = "/admin/users/invitations"
IMPORT = "/admin/users/import"
ADMIN = "responsable@emsi-edu.ma"
PASSWORD = "Éc0le!42"


def auth_headers(token: str) -> dict[str, str]:
    """Construit l’en-tête Bearer pour une session."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(
    client: TestClient, settings: Settings, db_engine: Engine
) -> dict[str, str]:
    """Prépare un administrateur authentifié."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session, settings, email=ADMIN, password=PASSWORD, role=UserRole.ADMIN
        )
    login = client.post(LOGIN, json={"email": ADMIN, "password": PASSWORD})
    assert login.status_code == HTTPStatus.OK
    return auth_headers(login.json()["access_token"])


def _build_xlsx(rows: list[list[str]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_excel_import_creates_students_and_ignores_extra_columns(
    client: TestClient,
    db_engine: Engine,
    settings: Settings,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """L’import Excel extrait nom + email, ignore les colonnes en trop et gère doublons/erreurs."""
    with Session(db_engine) as session, session.begin():
        create_local_account(
            session,
            settings,
            email="existing@emsi-edu.ma",
            password=PASSWORD,
            role=UserRole.STUDENT,
        )

    payload = _build_xlsx(
        [
            ["Nom", "Prénom", "Email académique", "Filière", "Année", "Groupe"],
            ["Alami", "Sara", "sara.alami@emsi-edu.ma", "IIR", "5ème", "G1"],
            ["Bennani", "Youssef", "youssef.bennani@emsi-edu.ma", "IIR", "5ème", "G2"],
            ["Alami", "Sara", "SARA.ALAMI@emsi-edu.ma", "IIR", "5ème", "G1"],
            ["Deja", "La", "existing@emsi-edu.ma", "IIR", "5ème", "G1"],
            ["Externe", "Ali", "ali@gmail.com", "IIR", "5ème", "G3"],
        ]
    )

    res = client.post(
        IMPORT,
        headers=admin_headers,
        files={
            "file": (
                "etudiants.xlsx",
                payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert res.status_code == HTTPStatus.OK
    body = res.json()
    assert body["created"] == 2
    assert body["skipped"] == 2
    assert len(body["errors"]) == 1
    assert body["errors"][0]["email"] == "ali@gmail.com"
    assert set(body["created_emails"]) == {
        "sara.alami@emsi-edu.ma",
        "youssef.bennani@emsi-edu.ma",
    }
    assert len(mail_outbox) == 2

    with Session(db_engine) as session:
        sara = session.scalar(
            select(User).where(User.email == "sara.alami@emsi-edu.ma")
        )
        assert sara is not None
        assert sara.name == "Sara Alami"
        assert sara.role == UserRole.STUDENT


def test_access_request_notifications_list_auto_clear_and_dismiss(
    client: TestClient,
    admin_headers: dict[str, str],
    mail_outbox: list[EmailMessage],
) -> None:
    """Les demandes d’accès apparaissent en notification puis disparaissent après invitation ou rejet."""
    r1 = client.post(ACCESS_REQUEST, json={"email": "demandeur1@emsi-edu.ma"})
    r2 = client.post(ACCESS_REQUEST, json={"email": "demandeur2@emsi-edu.ma"})
    assert r1.status_code == HTTPStatus.ACCEPTED
    assert r2.status_code == HTTPStatus.ACCEPTED

    listing = client.get(ACCESS_REQUESTS_ADMIN, headers=admin_headers)
    assert listing.status_code == HTTPStatus.OK
    emails = {item["email"] for item in listing.json()}
    assert emails == {"demandeur1@emsi-edu.ma", "demandeur2@emsi-edu.ma"}

    invite = client.post(
        INVITE,
        headers=admin_headers,
        json={"email": "demandeur1@emsi-edu.ma", "role": "student"},
    )
    assert invite.status_code == HTTPStatus.CREATED

    after_invite = client.get(ACCESS_REQUESTS_ADMIN, headers=admin_headers)
    assert after_invite.status_code == HTTPStatus.OK
    assert [item["email"] for item in after_invite.json()] == ["demandeur2@emsi-edu.ma"]

    dismiss = client.delete(
        ACCESS_REQUESTS_ADMIN,
        params={"email": "demandeur2@emsi-edu.ma"},
        headers=admin_headers,
    )
    assert dismiss.status_code == HTTPStatus.NO_CONTENT

    after_dismiss = client.get(ACCESS_REQUESTS_ADMIN, headers=admin_headers)
    assert after_dismiss.status_code == HTTPStatus.OK
    assert after_dismiss.json() == []
