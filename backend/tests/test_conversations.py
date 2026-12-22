"""Tests de l’historique et de l’isolation des conversations."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Message, MessageRole, User, UserRole
from app.rag_bridge import get_rag_gateway
from app.security import issue_token, signing_key

CONVERSATIONS_PATH = "/conversations"
LOGIN_PATH = "/auth/dev-login"
TEST_TITLE = "Révisions du semestre"
NOT_FOUND_BODY = {
    "detail": "Conversation introuvable.",
    "code": "CONVERSATION_NOT_FOUND",
}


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
        ("PATCH", f"{CONVERSATIONS_PATH}/00000000-0000-0000-0000-000000000001"),
        ("DELETE", f"{CONVERSATIONS_PATH}/00000000-0000-0000-0000-000000000001"),
    ],
)
def test_conversation_routes_require_login(
    client: TestClient, method: str, path: str
) -> None:
    """Vérifie le refus d’accès sans JWT sur les routes de conversation."""
    request_body = {"title": TEST_TITLE} if method in ("POST", "PATCH") else None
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
def test_t09_other_user_cannot_access_private_conversation(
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

    for method in ("GET", "PATCH", "DELETE"):
        payload = {"title": "Tentative de renommage"} if method == "PATCH" else None
        response = client.request(method, private_path, headers=intruder, json=payload)
        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json() == NOT_FOUND_BODY

    listed = client.get(CONVERSATIONS_PATH, headers=intruder)
    assert listed.status_code == HTTPStatus.OK
    assert [item["id"] for item in listed.json()] == [own_id]
    assert client.get(private_path, headers=owner).status_code == HTTPStatus.OK


def test_owner_can_rename_conversation(client: TestClient) -> None:
    """Retrouve le nouveau titre dans le détail et l’historique."""
    headers = log_in(client)
    path = f"{CONVERSATIONS_PATH}/{create_conversation(client, headers)}"
    renamed_title = "Planning du semestre"
    response = client.patch(path, headers=headers, json={"title": f" {renamed_title} "})
    assert response.status_code == HTTPStatus.OK
    assert response.json()["title"] == renamed_title
    assert client.get(path, headers=headers).json()["title"] == renamed_title
    assert client.get(CONVERSATIONS_PATH, headers=headers).json() == [response.json()]


@pytest.mark.parametrize("invalid_title", ["  ", "a" * 121])
def test_rename_rejects_an_invalid_title(
    client: TestClient, invalid_title: str
) -> None:
    """Refuse un titre vide ou trop long en conservant le titre enregistré."""
    headers = log_in(client)
    path = f"{CONVERSATIONS_PATH}/{create_conversation(client, headers)}"
    response = client.patch(path, headers=headers, json={"title": invalid_title})
    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert client.get(path, headers=headers).json()["title"] == TEST_TITLE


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


class EditingRag:
    """Passerelle déterministe pour vérifier la régénération et le contexte."""

    def __init__(self) -> None:
        """Prépare l’enregistrement des appels et une panne simulable."""
        self.histories: list[list[dict[str, str]] | None] = []
        self.failed = False

    def ask(self, question: str, history: list[dict[str, str]] | None = None) -> object:
        """Retourne une réponse et une source propres à la question."""
        self.histories.append(history)
        if self.failed:
            raise RuntimeError("RAG indisponible")
        return SimpleNamespace(
            answer=f"Réponse à {question}",
            sources=[
                SimpleNamespace(document_name="Test.txt", page=1, excerpt=question)
            ],
            is_grounded=True,
            abstained=False,
        )


@pytest.fixture
def editing_rag(application: FastAPI) -> EditingRag:
    """Branche une passerelle isolée du moteur de production."""
    rag = EditingRag()
    application.dependency_overrides[get_rag_gateway] = lambda: rag
    return rag


def send_test_question(
    client: TestClient, headers: dict[str, str], path: str, content: str
) -> dict:
    """Enregistre une paire question-réponse de test."""
    response = client.post(
        f"{path}/messages", headers=headers, json={"content": content}
    )
    assert response.status_code == HTTPStatus.CREATED
    return response.json()


def test_edit_question_replaces_pair_and_preserves_history(
    client: TestClient, editing_rag: EditingRag
) -> None:
    """Remplace la question et sa réponse sans ajouter de message à l’historique."""
    headers = log_in(client)
    path = f"{CONVERSATIONS_PATH}/{create_conversation(client, headers)}"
    first = send_test_question(client, headers, path, "Première question")
    second = send_test_question(client, headers, path, "Question suivante")
    edit_path = f"{path}/messages/{first['user_message']['id']}"

    response = client.patch(
        edit_path, headers=headers, json={"content": "Question corrigée"}
    )
    assert response.status_code == HTTPStatus.OK
    edited = response.json()
    assert edited["user_message"]["content"] == "Question corrigée"
    assert edited["assistant_message"]["content"] == "Réponse à Question corrigée"
    assert edited["assistant_message"]["sources"][0]["excerpt"] == "Question corrigée"
    for role in ("user_message", "assistant_message"):
        assert edited[role]["id"] == first[role]["id"]
        assert edited[role]["created_at"] == first[role]["created_at"]
    assert editing_rag.histories[-1] is None
    assert client.get(path, headers=log_in(client)).json()["messages"] == [
        edited["user_message"],
        edited["assistant_message"],
        second["user_message"],
        second["assistant_message"],
    ]

    following = client.patch(
        f"{path}/messages/{second['user_message']['id']}",
        headers=headers,
        json={"content": "Question suivante corrigée"},
    )
    assert following.status_code == HTTPStatus.OK
    assert editing_rag.histories[-1] == [
        {"role": "user", "content": "Question corrigée"},
        {"role": "assistant", "content": "Réponse à Question corrigée"},
    ]
    assert len(client.get(path, headers=headers).json()["messages"]) == 4


def test_edit_question_checks_owner_role_and_payload(
    client: TestClient, editing_rag: EditingRag
) -> None:
    """Refuse l’accès non authentifié, la conversation privée et la réponse assistant."""
    headers = log_in(client)
    path = f"{CONVERSATIONS_PATH}/{create_conversation(client, headers)}"
    exchange = send_test_question(client, headers, path, "Question initiale")
    edit_path = f"{path}/messages/{exchange['user_message']['id']}"
    payload = {"content": "Nouvelle question"}
    assert client.patch(edit_path, json=payload).status_code == HTTPStatus.UNAUTHORIZED
    assert (
        client.patch(
            edit_path, headers=log_in(client, UserRole.ADMIN), json=payload
        ).status_code
        == HTTPStatus.NOT_FOUND
    )
    assistant_path = f"{path}/messages/{exchange['assistant_message']['id']}"
    assert (
        client.patch(assistant_path, headers=headers, json=payload).status_code
        == HTTPStatus.NOT_FOUND
    )
    assert (
        client.patch(edit_path, headers=headers, json={"content": " "}).status_code
        == HTTPStatus.UNPROCESSABLE_ENTITY
    )
    assert len(editing_rag.histories) == 1
    assert client.get(path, headers=headers).json()["messages"] == [
        exchange["user_message"],
        exchange["assistant_message"],
    ]


def test_edit_question_recovers_after_rag_failure(
    client: TestClient, editing_rag: EditingRag
) -> None:
    """Une panne conserve la paire initiale et une nouvelle tentative la remplace."""
    headers = log_in(client)
    path = f"{CONVERSATIONS_PATH}/{create_conversation(client, headers)}"
    exchange = send_test_question(client, headers, path, "Avant")
    edit_path = f"{path}/messages/{exchange['user_message']['id']}"
    editing_rag.failed = True
    failed = client.patch(edit_path, headers=headers, json={"content": "Après"})
    assert failed.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert failed.json()["code"] == "RAG_UNAVAILABLE"
    assert client.get(path, headers=headers).json()["messages"] == [
        exchange["user_message"],
        exchange["assistant_message"],
    ]
    editing_rag.failed = False
    updated = client.patch(edit_path, headers=headers, json={"content": "Après"})
    assert updated.status_code == HTTPStatus.OK
    repeated = client.patch(edit_path, headers=headers, json={"content": "Après"})
    assert repeated.json() == updated.json()
    assert len(editing_rag.histories) == 3
    assert len(client.get(path, headers=headers).json()["messages"]) == 2


def test_edit_question_without_associated_response(
    client: TestClient, db_engine: Engine, editing_rag: EditingRag
) -> None:
    """Protège les questions historiques dont la réponse associée est absente."""
    headers = log_in(client)
    conversation_id = create_conversation(client, headers)
    with Session(db_engine) as session, session.begin():
        message = Message(
            conversation_id=UUID(conversation_id),
            role=MessageRole.USER,
            content="Question sans réponse",
            sources=[],
        )
        session.add(message)
        session.flush()
        message_id = message.id
    response = client.patch(
        f"{CONVERSATIONS_PATH}/{conversation_id}/messages/{message_id}",
        headers=headers,
        json={"content": "Question corrigée"},
    )
    assert response.status_code == HTTPStatus.CONFLICT
    assert response.json()["code"] == "MESSAGE_REPLY_MISSING"
    assert editing_rag.histories == []


def test_edit_historical_pair_with_equal_timestamps(
    client: TestClient, db_engine: Engine, editing_rag: EditingRag
) -> None:
    """Accepte les anciennes paires enregistrées à la même microseconde."""
    headers = log_in(client)
    conversation_id = create_conversation(client, headers)
    question_id = UUID("00000000-0000-0000-0000-000000000002")
    assistant_id = UUID("00000000-0000-0000-0000-000000000001")
    sent_at = datetime.now(UTC)
    with Session(db_engine) as session, session.begin():
        session.add_all(
            [
                Message(
                    id=assistant_id,
                    conversation_id=UUID(conversation_id),
                    role=MessageRole.ASSISTANT,
                    content="Ancienne réponse",
                    sources=[],
                    created_at=sent_at,
                ),
                Message(
                    id=question_id,
                    conversation_id=UUID(conversation_id),
                    role=MessageRole.USER,
                    content="Ancienne question",
                    sources=[],
                    created_at=sent_at,
                ),
            ]
        )
    path = f"{CONVERSATIONS_PATH}/{conversation_id}"
    assert [
        message["role"]
        for message in client.get(path, headers=headers).json()["messages"]
    ] == ["user", "assistant"]
    edited = client.patch(
        f"{path}/messages/{question_id}",
        headers=headers,
        json={"content": "Question mise à jour"},
    )
    assert edited.status_code == HTTPStatus.OK
    assert edited.json()["assistant_message"]["id"] == str(assistant_id)
    assert len(client.get(path, headers=headers).json()["messages"]) == 2
