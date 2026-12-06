"""Tests de la route publique de santé."""

from http import HTTPStatus

from fastapi.testclient import TestClient

from app.main import app


def test_health_is_public() -> None:
    """Vérifie que l’API répond à une requête sans jeton."""
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == HTTPStatus.OK
    assert response.json() == {"status": "ok"}
