"""Prépare une base locale en mémoire pour les tests d’API."""

from collections.abc import Iterator
from datetime import UTC, datetime
from email.message import EmailMessage
from sqlite3 import Connection
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import JSON, MetaData, create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app import registration_mail
from app.config import Settings
from app.db import get_db
from app.main import create_app
from app.models import (
    Chunk,
    Conversation,
    Document,
    Message,
    User,
    account_access_requests,
    microsoft_codes,
    microsoft_flows,
    password_reset_requests,
    registration_invitations,
    registration_setup,
    student_registration_codes,
)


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
    models = (
        User.__table__,
        Conversation.__table__,
        Message.__table__,
        Document.__table__,
        Chunk.__table__,
    )
    for source in (
        *models,
        microsoft_flows,
        microsoft_codes,
        account_access_requests,
        password_reset_requests,
        registration_invitations,
        registration_setup,
        student_registration_codes,
    ):
        table = source.to_metadata(metadata)
        if source is Message.__table__:
            table.c.sources.type = JSON()
            table.c.sources.server_default = None
        if source is microsoft_flows:
            table.c.flow.type = JSON()
    metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def settings() -> Settings:
    """Configure le JWT de test indépendamment du fichier local."""
    return Settings(
        env="dev",
        dev_login_enabled=True,
        database_url=None,
        jwt_secret=SecretStr("x" * 32),
        admin_emails="",
        smtp_host="",
        smtp_from="",
        smtp_username="",
        smtp_password=None,
    )


@pytest.fixture
def mail_outbox(
    settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> list[EmailMessage]:
    """Capture les messages sans se connecter à un relais externe."""
    settings.smtp_host = "relay.example.test"
    settings.smtp_from = "assistant@example.test"
    messages: list[EmailMessage] = []

    def capture(_: Settings, message: EmailMessage) -> None:
        """Conserve le message qui aurait été envoyé."""
        messages.append(message)

    monkeypatch.setattr(registration_mail, "send_mail", capture)
    return messages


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
