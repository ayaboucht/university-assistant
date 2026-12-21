"""Tests d’intégration RAG (scénarios T05, T06, T11 et T12)."""

from http import HTTPStatus
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.models import UserRole
from app.rag_bridge import EmsiRagGateway, get_rag_gateway


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Configure un environnement de test isolé avec répertoire d’upload."""
    return Settings(
        env="dev",
        dev_login_enabled=True,
        database_url=None,
        jwt_secret=SecretStr("x" * 32),
        upload_dir=tmp_path / "uploads",
    )


def _log_in(client: TestClient, role: UserRole) -> dict[str, str]:
    """Connecte un compte de test et retourne son en-tête Bearer."""
    response = client.post("/auth/dev-login", json={"role": role.value})
    assert response.status_code == HTTPStatus.OK
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def _with_in_memory_rag(application: FastAPI, settings: Settings) -> None:
    """Configure une passerelle emsi_rag en mémoire pour les tests d’intégration."""
    rag_settings = settings.model_copy(
        update={
            "rag_enabled": True,
            "rag_embedder": "hashing",
            "rag_threshold": 0.20,
            "database_url": None,
            "llm_api_key": None,
            "gemini_api_key": None,
        }
    )
    gateway = EmsiRagGateway(rag_settings)
    application.dependency_overrides[get_rag_gateway] = lambda: gateway


def test_t05_t06_t12_rag_upload_ask_abstain_and_deactivate(
    application: FastAPI,
    client: TestClient,
    settings: Settings,
) -> None:
    """Valide T05 (réponse sourcée), T06 (refus prudent) et T12 (désactivation)."""
    _with_in_memory_rag(application, settings)
    admin_headers = _log_in(client, UserRole.ADMIN)
    student_headers = _log_in(client, UserRole.STUDENT)

    # T03/T04 avec indexation RAG : import d’un TXT valide
    content = (
        "Les examens du second semestre se déroulent du 15 juin au 26 juin 2026 "
        "sur le campus EMSI."
    ).encode()
    upload = client.post(
        "/documents",
        headers=admin_headers,
        files={"file": ("calendrier_examens.txt", content, "text/plain")},
        data={"category": "planning"},
    )
    assert upload.status_code == HTTPStatus.CREATED
    doc = upload.json()
    assert doc["status"] == "indexed"
    assert (Path(settings.upload_dir) / f"{doc['sha256']}.txt").exists()

    # Création d’une conversation étudiante
    conv = client.post(
        "/conversations",
        headers=student_headers,
        json={"title": "Examens S2"},
    )
    assert conv.status_code == HTTPStatus.CREATED
    conv_id = conv.json()["id"]

    # T05 : question couverte par le corpus
    reply = client.post(
        f"/conversations/{conv_id}/messages",
        headers=student_headers,
        json={"content": "Quand se déroulent les examens du second semestre ?"},
    )
    assert reply.status_code == HTTPStatus.CREATED
    assistant_msg = reply.json()["assistant_message"]
    assert assistant_msg["is_grounded"] is True
    assert assistant_msg["abstained"] is False
    assert assistant_msg["sources"][0]["document_name"] == "calendrier_examens.txt"
    assert assistant_msg["sources"][0]["document_id"] == doc["id"]

    # T06 : question hors corpus -> refus prudent
    out_of_scope = client.post(
        f"/conversations/{conv_id}/messages",
        headers=student_headers,
        json={"content": "Quel est le tarif du parking souterrain à Rabat ?"},
    )
    assert out_of_scope.status_code == HTTPStatus.CREATED
    abstain_msg = out_of_scope.json()["assistant_message"]
    assert abstain_msg["abstained"] is True
    assert abstain_msg["is_grounded"] is False
    assert abstain_msg["sources"] == []

    # T12 : désactivation du document -> n’est plus utilisé pour répondre
    deactivated = client.patch(
        f"/documents/{doc['id']}",
        headers=admin_headers,
        json={"is_active": False},
    )
    assert deactivated.status_code == HTTPStatus.OK
    assert deactivated.json()["is_active"] is False

    after_deactivation = client.post(
        f"/conversations/{conv_id}/messages",
        headers=student_headers,
        json={"content": "Quand se déroulent les examens du second semestre ?"},
    )
    assert after_deactivation.status_code == HTTPStatus.CREATED
    assert after_deactivation.json()["assistant_message"]["abstained"] is True


def test_t11_rag_unavailable_returns_controlled_503(
    application: FastAPI,
    client: TestClient,
) -> None:
    """Valide T11 : erreur 503 propre si le moteur RAG est indisponible."""

    class BrokenRag:
        def ask(self, _question: str) -> object:
            raise RuntimeError("LLM hors service")

    application.dependency_overrides[get_rag_gateway] = lambda: BrokenRag()
    student_headers = _log_in(client, UserRole.STUDENT)

    conv = client.post(
        "/conversations",
        headers=student_headers,
        json={"title": "Test panne RAG"},
    )
    conv_id = conv.json()["id"]

    response = client.post(
        f"/conversations/{conv_id}/messages",
        headers=student_headers,
        json={"content": "Bonjour"},
    )
    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json()["code"] == "RAG_UNAVAILABLE"


def test_document_deletion_removes_indexed_chunks(
    application: FastAPI, client: TestClient, settings: Settings
) -> None:
    """La suppression définitive retire les vecteurs du corpus interrogeable."""
    _with_in_memory_rag(application, settings)
    admin_headers = _log_in(client, UserRole.ADMIN)
    content = b"Les examens du second semestre auront lieu en juin 2026."
    upload = client.post(
        "/documents",
        headers=admin_headers,
        files={"file": ("examens.txt", content, "text/plain")},
    )
    assert upload.status_code == HTTPStatus.CREATED
    document = upload.json()
    assert document["status"] == "indexed"

    gateway = application.dependency_overrides[get_rag_gateway]()
    question = "Quand auront lieu les examens du second semestre ?"
    assert gateway.ask(question).is_grounded

    removed = client.delete(f"/documents/{document['id']}", headers=admin_headers)
    assert removed.status_code == HTTPStatus.NO_CONTENT
    assert gateway.ask(question).abstained
    assert client.get("/documents", headers=admin_headers).json() == []
    assert not (settings.upload_dir / f"{document['sha256']}.txt").exists()


def test_follow_up_question_receives_last_10_messages_in_history(
    application: FastAPI,
    client: TestClient,
    settings: Settings,
) -> None:
    """Vérifie que les 10 derniers messages sont transmis au RAG en suivi."""
    _with_in_memory_rag(application, settings)
    admin_headers = _log_in(client, UserRole.ADMIN)
    student_headers = _log_in(client, UserRole.STUDENT)

    content = (
        "Le Master MIAGE IA2 forme des spécialistes en intelligence artificielle. "
        "Les débouchés incluent Data Scientist et Ingénieur IA."
    ).encode()
    upload = client.post(
        "/documents",
        headers=admin_headers,
        files={"file": ("plaquette_ia2.txt", content, "text/plain")},
    )
    assert upload.status_code == HTTPStatus.CREATED

    conv = client.post(
        "/conversations",
        headers=student_headers,
        json={"title": "Suivi Master IA2"},
    )
    conv_id = conv.json()["id"]

    first = client.post(
        f"/conversations/{conv_id}/messages",
        headers=student_headers,
        json={"content": "Parle-moi du Master MIAGE IA2"},
    )
    assert first.status_code == HTTPStatus.CREATED

    follow_up = client.post(
        f"/conversations/{conv_id}/messages",
        headers=student_headers,
        json={"content": "Et quels sont ses débouchés ?"},
    )
    assert follow_up.status_code == HTTPStatus.CREATED
    msg = follow_up.json()["assistant_message"]
    assert msg["is_grounded"] is True
    assert msg["abstained"] is False
    assert msg["sources"][0]["document_name"] == "plaquette_ia2.txt"


def test_history_is_capped_at_10_messages(
    application: FastAPI,
    client: TestClient,
) -> None:
    """Vérifie que seul un maximum de 10 messages précédents est envoyé au RAG."""
    from types import SimpleNamespace

    captured_histories: list[list[dict[str, str]] | None] = []

    class SpyRag:
        def ask(
            self, question: str, history: list[dict[str, str]] | None = None
        ) -> object:
            captured_histories.append(history)
            return SimpleNamespace(
                answer=f"Réponse à : {question}",
                sources=[],
                is_grounded=True,
                abstained=False,
            )

    application.dependency_overrides[get_rag_gateway] = lambda: SpyRag()
    student_headers = _log_in(client, UserRole.STUDENT)
    conv_id = client.post(
        "/conversations",
        headers=student_headers,
        json={"title": "Historique 10"},
    ).json()["id"]

    for i in range(7):
        res = client.post(
            f"/conversations/{conv_id}/messages",
            headers=student_headers,
            json={"content": f"Question {i}"},
        )
        assert res.status_code == HTTPStatus.CREATED

    assert captured_histories[0] is None
    assert len(captured_histories[-1] or []) == 10
    assert captured_histories[-1][0]["content"] == "Question 1"
