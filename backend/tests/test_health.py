"""Tests de la route publique de santé."""

from http import HTTPStatus
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.main import create_app

HEALTH_PATH = "/health"
DATABASE_URL = "postgresql+psycopg://localhost/emsi_test"


def test_health_is_public() -> None:
    """Vérifie la réponse publique lorsque la base répond."""
    with patch("app.main.create_engine", return_value=create_engine("sqlite://")):
        app = create_app(Settings(database_url=DATABASE_URL))

    with TestClient(app) as client:
        response = client.get(HEALTH_PATH)

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}


def test_health_reports_unconfigured_database() -> None:
    """Vérifie le statut renvoyé en l’absence d’URL PostgreSQL."""
    with TestClient(create_app(Settings(database_url=None))) as client:
        response = client.get(HEALTH_PATH)

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json() == {
        "detail": "La base de données est indisponible.",
        "code": "DATABASE_UNAVAILABLE",
    }


def test_health_reports_unreachable_database() -> None:
    """Vérifie qu’une erreur de connexion produit une réponse contrôlée."""
    engine = create_engine("sqlite://")
    failure = OperationalError(None, None, ConnectionError("Connexion refusée"))
    with patch("app.main.create_engine", return_value=engine):
        app = create_app(Settings(database_url=DATABASE_URL))

    with (
        patch.object(engine, "connect", side_effect=failure),
        TestClient(app) as client,
    ):
        response = client.get(HEALTH_PATH)

    assert response.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert response.json()["code"] == "DATABASE_UNAVAILABLE"
