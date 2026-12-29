"""Tests du contrat d’erreur et de la reprise après un échec."""

from http import HTTPStatus
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError

from app.config import Settings
from app.main import create_app

HEALTH_PATH = "/health"
MALFORMED_INPUT = "donnee-privee-de-test"


def test_unknown_route_uses_public_error_format(client: TestClient) -> None:
    """Vérifie le JSON d’erreur produit par une route inconnue."""
    response = client.get("/route-inconnue")

    assert response.status_code == HTTPStatus.NOT_FOUND
    assert response.headers["Content-Type"] == "application/json; charset=utf-8"
    assert response.json() == {
        "detail": "La route demandée est introuvable.",
        "code": "NOT_FOUND",
    }


def test_method_error_preserves_allow_header(client: TestClient) -> None:
    """Vérifie que l’erreur 405 conserve les méthodes autorisées."""
    response = client.delete(HEALTH_PATH)

    assert response.status_code == HTTPStatus.METHOD_NOT_ALLOWED
    assert response.headers["Allow"] in {"GET", "GET, HEAD"}
    assert response.json() == {
        "detail": "Cette méthode HTTP est interdite pour la route.",
        "code": "METHOD_NOT_ALLOWED",
    }


def test_malformed_multipart_returns_controlled_error(client: TestClient) -> None:
    """Vérifie la réponse quand le formulaire d’import est illisible."""
    login = client.post("/auth/dev-login", json={"role": "admin"})
    assert login.status_code == HTTPStatus.OK
    response = client.post(
        "/documents",
        headers={
            "Authorization": "Bearer " + login.json()["access_token"],
            "Content-Type": "multipart/form-data",
        },
        content=MALFORMED_INPUT,
    )

    assert response.status_code == HTTPStatus.BAD_REQUEST
    assert response.json() == {
        "detail": "La requête est incorrecte.",
        "code": "BAD_REQUEST",
    }
    assert MALFORMED_INPUT not in response.text


def test_invalid_json_hides_input(client: TestClient) -> None:
    """Vérifie qu’un JSON invalide produit une erreur sans écho des données reçues."""
    response = client.post(
        "/auth/dev-login",
        headers={"Content-Type": "application/json"},
        content=f'{{"role": {MALFORMED_INPUT}}}',
    )

    assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
    assert response.json() == {
        "detail": "Les données de la requête sont invalides.",
        "code": "VALIDATION_ERROR",
    }
    assert MALFORMED_INPUT not in response.text


@pytest.mark.parametrize(
    ("failure", "status", "detail", "code"),
    [
        (
            OperationalError(None, None, ConnectionError(MALFORMED_INPUT)),
            HTTPStatus.SERVICE_UNAVAILABLE,
            "La base de données est indisponible.",
            "DATABASE_UNAVAILABLE",
        ),
        (
            RuntimeError(MALFORMED_INPUT),
            HTTPStatus.INTERNAL_SERVER_ERROR,
            "Une erreur interne est survenue.",
            "INTERNAL_ERROR",
        ),
    ],
)
def test_service_recovers_after_error(
    failure: Exception, status: HTTPStatus, detail: str, code: str
) -> None:
    """Vérifie l’erreur publique et la santé de l’API à la requête suivante."""
    engine = create_engine("sqlite://")
    with patch("app.main.create_engine", return_value=engine):
        app = create_app(Settings(database_url="postgresql://localhost/emsi_test"))

    with TestClient(app, raise_server_exceptions=False) as client:
        with patch.object(engine, "connect", side_effect=failure):
            response = client.get(HEALTH_PATH)
        follow_up = client.get(HEALTH_PATH)

    assert response.status_code == status
    assert response.json() == {"detail": detail, "code": code}
    assert MALFORMED_INPUT not in response.text
    assert follow_up.status_code == HTTPStatus.OK
    assert follow_up.json() == {"status": "ok"}
