"""Tests de l’import et de la désactivation des documents."""

from hashlib import sha256
from http import HTTPStatus
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.models import UserRole

DOCUMENTS_PATH = "/documents"
DOCUMENT_PATH = f"{DOCUMENTS_PATH}/00000000-0000-0000-0000-000000000001"
PDF_CONTENT = (
    b"%PDF-1.4\n"
    b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
    b"2 0 obj\n<< /Type /Pages /Count 1 /Kids [3 0 R] >>\nendobj\n"
    b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 200] >>\nendobj\n"
    b"xref\n0 4\n"
    b"0000000000 65535 f \n0000000009 00000 n \n"
    b"0000000058 00000 n \n0000000115 00000 n \n"
    b"trailer\n<< /Size 4 /Root 1 0 R >>\nstartxref\n186\n%%EOF\n"
)
TEXT_CONTENT = "Règlement des examens".encode()
PDF_UPLOAD = {"file": ("Reglement.pdf", PDF_CONTENT, "application/pdf")}
DEACTIVATION = {"is_active": False}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Stocke les fichiers dans un répertoire propre à chaque test."""
    return Settings(
        env="dev",
        dev_login_enabled=True,
        database_url=None,
        jwt_secret=SecretStr("x" * 32),
        upload_dir=tmp_path / "uploads",
    )


def log_in(client: TestClient, role: UserRole) -> dict[str, str]:
    """Connecte un compte de test et récupère son en-tête Bearer."""
    response = client.post("/auth/dev-login", json={"role": role.value})
    assert response.status_code == HTTPStatus.OK
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    """Connecte le compte autorisé à administrer les documents."""
    return log_in(client, UserRole.ADMIN)


@pytest.mark.parametrize(
    ("filename", "content", "media_type"),
    [
        ("Règlement.pdf", PDF_CONTENT, "application/pdf"),
        ("Règlement.txt", TEXT_CONTENT, "text/plain"),
    ],
)
def test_admin_uploads_and_lists_document(
    client: TestClient,
    admin_headers: dict[str, str],
    settings: Settings,
    filename: str,
    content: bytes,
    media_type: str,
) -> None:
    """Vérifie le stockage et l’état visible pour les imports PDF et TXT."""
    response = client.post(
        DOCUMENTS_PATH,
        headers=admin_headers,
        files={"file": (filename, content, media_type)},
        data={
            "category": "Examens",
            "academic_year": "2026-2027",
            "program": "IIR",
            "semester": "S1",
            "valid_until": "2027-06-30",
            "version": "1",
        },
    )

    assert response.status_code == HTTPStatus.CREATED
    document = response.json()
    assert document["filename"] == filename
    assert document["category"] == "Examens"
    assert document["valid_until"] == "2027-06-30"
    assert document["status"] == "uploaded"
    assert document["is_active"] is True
    fingerprint = sha256(content).hexdigest()
    assert document["sha256"] == fingerprint
    assert document["error_message"] is None
    assert (
        settings.upload_dir / f"{fingerprint}{Path(filename).suffix}"
    ).read_bytes() == content

    listing = client.get(DOCUMENTS_PATH, headers=admin_headers)
    assert listing.status_code == HTTPStatus.OK
    assert listing.json() == [document]


def test_duplicate_upload_does_not_create_a_second_file(
    client: TestClient, admin_headers: dict[str, str], settings: Settings
) -> None:
    """Refuse un deuxième import du même contenu sous un autre nom."""
    created = client.post(DOCUMENTS_PATH, headers=admin_headers, files=PDF_UPLOAD)
    assert created.status_code == HTTPStatus.CREATED

    duplicate = client.post(
        DOCUMENTS_PATH,
        headers=admin_headers,
        files={"file": ("Copie.pdf", PDF_CONTENT, "application/pdf")},
    )

    assert duplicate.status_code == HTTPStatus.CONFLICT
    assert duplicate.json()["code"] == "DOCUMENT_DUPLICATE"
    assert len(list(settings.upload_dir.iterdir())) == 1
    assert client.get(DOCUMENTS_PATH, headers=admin_headers).json() == [created.json()]


def test_failed_storage_can_be_retried(
    client: TestClient, admin_headers: dict[str, str], settings: Settings
) -> None:
    """Vérifie l’annulation de l’import et la reprise après une erreur de stockage."""
    with patch(
        "app.uploads.StagedUpload.store", side_effect=OSError("Disque indisponible")
    ):
        failure = client.post(DOCUMENTS_PATH, headers=admin_headers, files=PDF_UPLOAD)

    assert failure.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert failure.json() == {
        "detail": "Le stockage des documents est indisponible.",
        "code": "DOCUMENT_STORAGE_UNAVAILABLE",
    }
    assert not list(settings.upload_dir.iterdir())
    assert client.get(DOCUMENTS_PATH, headers=admin_headers).json() == []
    retry = client.post(DOCUMENTS_PATH, headers=admin_headers, files=PDF_UPLOAD)
    assert retry.status_code == HTTPStatus.CREATED
    assert len(list(settings.upload_dir.iterdir())) == 1


@pytest.mark.parametrize(
    ("filename", "content", "status", "code"),
    [
        (
            "notes.csv",
            b"notes",
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            "DOCUMENT_TYPE_UNSUPPORTED",
        ),
        (
            "notes.pdf",
            b"notes",
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            "DOCUMENT_TYPE_UNSUPPORTED",
        ),
        (
            "notes.txt",
            b"\x00\xff",
            HTTPStatus.UNSUPPORTED_MEDIA_TYPE,
            "DOCUMENT_TYPE_UNSUPPORTED",
        ),
        ("vide.txt", b"", HTTPStatus.UNPROCESSABLE_ENTITY, "DOCUMENT_EMPTY"),
    ],
)
def test_rejects_invalid_upload(
    client: TestClient,
    admin_headers: dict[str, str],
    settings: Settings,
    filename: str,
    content: bytes,
    status: HTTPStatus,
    code: str,
) -> None:
    """Refuse les fichiers incorrects et retire le fichier de travail."""
    response = client.post(
        DOCUMENTS_PATH,
        headers=admin_headers,
        files={"file": (filename, content, "application/octet-stream")},
    )

    assert response.status_code == status
    assert response.json()["code"] == code
    assert not list(settings.upload_dir.glob("*"))
    assert client.get(DOCUMENTS_PATH, headers=admin_headers).json() == []


@pytest.mark.parametrize(
    ("method", "path"),
    [("GET", DOCUMENTS_PATH), ("POST", DOCUMENTS_PATH), ("PATCH", DOCUMENT_PATH)],
)
@pytest.mark.parametrize(
    ("role", "status", "code"),
    [
        (None, HTTPStatus.UNAUTHORIZED, "AUTH_REQUIRED"),
        (UserRole.STUDENT, HTTPStatus.FORBIDDEN, "ADMIN_REQUIRED"),
    ],
)
def test_document_routes_require_admin(
    client: TestClient,
    method: str,
    path: str,
    role: UserRole | None,
    status: HTTPStatus,
    code: str,
) -> None:
    """Refuse les trois opérations à un étudiant ou à un client sans JWT."""
    headers = log_in(client, role) if role else {}
    response = client.request(
        method,
        path,
        headers=headers,
        files=PDF_UPLOAD if method == "POST" else None,
        json=DEACTIVATION if method == "PATCH" else None,
    )

    assert response.status_code == status
    assert response.json()["code"] == code


def test_admin_deactivates_document(
    client: TestClient, admin_headers: dict[str, str], settings: Settings
) -> None:
    """Désactive un document sans effacer le fichier ni changer son statut."""
    created = client.post(DOCUMENTS_PATH, headers=admin_headers, files=PDF_UPLOAD)
    assert created.status_code == HTTPStatus.CREATED
    document = created.json()
    path = f"{DOCUMENTS_PATH}/{document['id']}"

    response = client.patch(path, headers=admin_headers, json=DEACTIVATION)

    assert response.status_code == HTTPStatus.OK
    expected = {**document, "is_active": False}
    assert response.json() == expected
    assert client.get(DOCUMENTS_PATH, headers=admin_headers).json() == [expected]
    assert (
        client.patch(path, headers=admin_headers, json=DEACTIVATION).json() == expected
    )
    assert (
        settings.upload_dir / f"{document['sha256']}.pdf"
    ).read_bytes() == PDF_CONTENT


def test_deactivation_of_unknown_document(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    """Retourne une erreur contrôlée pour un identifiant absent."""
    response = client.patch(DOCUMENT_PATH, headers=admin_headers, json=DEACTIVATION)

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.json()["code"] == "DOCUMENT_NOT_FOUND"
