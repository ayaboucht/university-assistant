"""Tests de l’historique et de l’isolation des conversations."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from sqlite3 import Connection
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import JSON, MetaData, create_engine, event, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings
from app.db import get_db
from app.main import create_app
from app.models import Conversation, Message, MessageRole, User, UserRole
from app.security import issue_token, signing_key

CONVERSATIONS_PATH = "/conversations"
LOGIN_PATH = "/auth/dev-login"
TEST_TITLE = "Révisions du semestre"
NOT_FOUND_BODY = {
    "detail": "Conversation introuvable.",
    "code": "CONVERSATION_NOT_FOUND",
}


def configure_sqlite(connection: Connection, _record: object) -> None:
    """Active les clés étrangères et fournit les valeurs générées pour les tests."""
    connection.execute("PRAGMA foreign_keys=ON")
    connection.create_function("gen_random_uuid", 0, lambda: uuid4().hex)
    connection.create_function(
        "clock_timestamp", 0, lambda: datetime.now(UTC).isoformat()
    )


@pytest.fixture
def db_engine() -> Iterator[Engine]:
    """Prépare une copie locale du schéma pour des tests sans base externe."""
    engine = create_engine(
        "sqlite://",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )
    event.listen(engine, "connect", configure_sqlite)
    metadata = MetaData()
    for model in (User, Conversation, Message):
        table = model.__table__.to_metadata(metadata)
        if model is Message:
            table.c.sources.type = JSON()
            table.c.sources.server_default = None
    metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def settings() -> Settings:
    """Configure le JWT de test indépendamment du fichier local."""
    return Settings(env="dev", database_url=None, jwt_secret=SecretStr("x" * 32))


@pytest.fixture
def application(settings: Settings, db_engine: Engine) -> FastAPI:
    """Connecte les routes à des sessions SQLAlchemy de test."""
    app = create_app(settings)

    def override_db() -> Iterator[Session]:
        """Ouvre une session séparée pour chaque requête."""
        with Session(db_engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    return app


@pytest.fixture
def client(application: FastAPI) -> Iterator[TestClient]:
    """Ouvre l’API de test."""
    with TestClient(application) as test_client:
        yield test_client


def log_in(client: TestClient, role: UserRole = UserRole.STUDENT) -> dict[str, str]:
    """Connecte un compte fictif et retourne son en-tête Bearer."""
    response = client.post(LOGIN_PATH, json={"role": role.value})
    assert response.status_code == HTTPStatus.OK
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def create_conversation(
    client: TestClient, headers: dict[str, str], title: str = TEST_TITLE
) -> str:
    """Crée une conversation et retourne son identifiant."""
    response = client.post(CONVERSATIONS_PATH, json={"title": title}, headers=headers)
    assert response.status_code == HTTPStatus.CREATED
    return response.json()["id"]


def test_create_and_read_empty_conversation(client: TestClient) -> None:
    """Vérifie le titre, son encodage et la lecture d’une conversation vide."""
    headers = log_in(client)
    response = client.post(
        CONVERSATIONS_PATH, json={"title": f"  {TEST_TITLE}  "}, headers=headers
    )

    assert response.status_code == HTTPStatus.CREATED
    assert response.headers["Content-Type"] == "application/json; charset=utf-8"
    created = response.json()
    assert created["title"] == TEST_TITLE
    detail = client.get(f"{CONVERSATIONS_PATH}/{created['id']}", headers=headers)
    assert detail.status_code == HTTPStatus.OK
    assert detail.json() == {**created, "messages": []}


def test_blank_title_is_rejected(client: TestClient) -> None:
    """Vérifie qu’un titre composé d’espaces ne crée aucune conversation."""
    headers = log_in(client)
    response = client.post(CONVERSATIONS_PATH, json={"title": "  "}, headers=headers)

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert client.get(CONVERSATIONS_PATH, headers=headers).json() == []


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", CONVERSATIONS_PATH),
        ("POST", CONVERSATIONS_PATH),
        ("GET", f"{CONVERSATIONS_PATH}/00000000-0000-0000-0000-000000000001"),
        ("DELETE", f"{CONVERSATIONS_PATH}/00000000-0000-0000-0000-000000000001"),
    ],
)
def test_conversation_routes_require_login(
    client: TestClient, method: str, path: str
) -> None:
    """Vérifie le refus d’accès sans JWT sur les quatre routes."""
    request_body = {"title": TEST_TITLE} if method == "POST" else None
    response = client.request(method, path, json=request_body)

    assert response.status_code == HTTPStatus.UNAUTHORIZED
    assert response.json()["code"] == "AUTH_REQUIRED"


def test_t07_messages_are_chronological(client: TestClient, db_engine: Engine) -> None:
    """Retrouve les messages dans l’ordre des dates avec leurs sources."""
    headers = log_in(client)
    conversation_id = create_conversation(client, headers)
    sent_at = datetime.now(UTC)
    source = {
        "document_id": "doc_123",
        "document_name": "Règlement.pdf",
        "page": 1,
        "excerpt": "Source de test.",
    }
    with Session(db_engine) as session, session.begin():
        session.add_all(
            [
                Message(
                    conversation_id=UUID(conversation_id),
                    role=MessageRole.ASSISTANT,
                    content="Réponse",
                    sources=[source],
                    is_grounded=True,
                    created_at=sent_at + timedelta(seconds=1),
                ),
                Message(
                    conversation_id=UUID(conversation_id),
                    role=MessageRole.USER,
                    content="Question",
                    sources=[],
                    created_at=sent_at,
                ),
            ]
        )

    response = client.get(f"{CONVERSATIONS_PATH}/{conversation_id}", headers=headers)

    assert response.status_code == HTTPStatus.OK
    question, answer = response.json()["messages"]
    assert (question["role"], question["content"]) == ("user", "Question")
    assert (answer["role"], answer["content"]) == ("assistant", "Réponse")
    assert answer["sources"] == [source]
    assert answer["is_grounded"] is True
    assert answer["abstained"] is False


def test_t08_history_survives_reconnection(application: FastAPI) -> None:
    """Retrouve la conversation après une nouvelle connexion du même compte."""
    with TestClient(application) as first_client:
        conversation_id = create_conversation(first_client, log_in(first_client))

    with TestClient(application) as next_client:
        assert (
            next_client.get(CONVERSATIONS_PATH).status_code == HTTPStatus.UNAUTHORIZED
        )
        history = next_client.get(CONVERSATIONS_PATH, headers=log_in(next_client))

    assert history.status_code == HTTPStatus.OK
    assert [item["id"] for item in history.json()] == [conversation_id]


@pytest.mark.parametrize("other_role", list(UserRole))
def test_t09_other_user_cannot_read_or_delete_private_conversation(
    client: TestClient, db_engine: Engine, settings: Settings, other_role: UserRole
) -> None:
    """Vérifie que ni un autre étudiant ni un admin n’accèdent à l’historique privé."""
    owner = log_in(client)
    private_id = create_conversation(client, owner)
    with Session(db_engine) as session, session.begin():
        other = User(email="other@example.test", role=other_role)
        session.add(other)
        session.flush()
        token = issue_token(other, settings, signing_key(settings))
    intruder = {"Authorization": "Bearer " + token}
    own_id = create_conversation(client, intruder)
    private_path = f"{CONVERSATIONS_PATH}/{private_id}"

    for method in ("GET", "DELETE"):
        response = client.request(method, private_path, headers=intruder)
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json() == NOT_FOUND_BODY

    listed = client.get(CONVERSATIONS_PATH, headers=intruder)
    assert listed.status_code == HTTPStatus.OK
    assert [item["id"] for item in listed.json()] == [own_id]
    assert client.get(private_path, headers=owner).status_code == HTTPStatus.OK


def test_owner_deletes_conversation_and_messages(
    client: TestClient, db_engine: Engine
) -> None:
    """Vérifie la suppression et l’effacement des messages associés."""
    headers = log_in(client)
    conversation_id = create_conversation(client, headers)
    path = f"{CONVERSATIONS_PATH}/{conversation_id}"
    with Session(db_engine) as session, session.begin():
        session.add(
            Message(
                conversation_id=UUID(conversation_id),
                role=MessageRole.USER,
                content="Message",
                sources=[],
            )
        )

    response = client.delete(path, headers=headers)

    assert response.status_code == HTTPStatus.NO_CONTENT
    assert response.content == b""
    assert client.get(path, headers=headers).json() == NOT_FOUND_BODY
    assert client.delete(path, headers=headers).status_code == HTTPStatus.NOT_FOUND
    with Session(db_engine) as session:
        assert session.scalar(select(func.count()).select_from(Message)) == 0
