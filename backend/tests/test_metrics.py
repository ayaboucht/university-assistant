"""Tests de l’instrumentation Prometheus et de la route /metrics."""

from http import HTTPStatus
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine

from app.config import Settings
from app.main import create_app

METRICS_PATH = "/metrics"
HEALTH_PATH = "/health"
TEST_TOKEN = "test-metrics-token-secret-value"


def _sample_value(text: str, metric_line_prefix: str) -> float | None:
    """Extrait la valeur numérique d’une ligne Prometheus donnée."""
    for line in text.splitlines():
        if line.startswith(metric_line_prefix):
            return float(line.split()[-1])
    return None


def test_metrics_requires_token_when_configured() -> None:
    """Vérifie que /metrics refuse l’accès sans jeton Bearer valide."""
    app = create_app(
        Settings(env="prod", metrics_token=SecretStr(TEST_TOKEN), database_url=None)
    )

    with TestClient(app) as client:
        missing = client.get(METRICS_PATH)
        invalid = client.get(
            METRICS_PATH, headers={"Authorization": "Bearer mauvais-jeton"}
        )
        valid = client.get(
            METRICS_PATH, headers={"Authorization": f"Bearer {TEST_TOKEN}"}
        )

    assert missing.status_code == HTTPStatus.UNAUTHORIZED
    assert invalid.status_code == HTTPStatus.UNAUTHORIZED
    assert valid.status_code == HTTPStatus.OK
    assert "text/plain" in valid.headers["content-type"]
    assert "emsi_backend_up 1.0" in valid.text


def test_metrics_is_denied_in_prod_without_token() -> None:
    """Vérifie le blocage par défaut en production sans METRICS_TOKEN."""
    app = create_app(Settings(env="prod", metrics_token=None, database_url=None))

    with TestClient(app) as client:
        response = client.get(METRICS_PATH)

    assert response.status_code == HTTPStatus.FORBIDDEN
    assert response.json()["code"] == "METRICS_ACCESS_DENIED"


def test_metrics_returns_not_found_when_disabled() -> None:
    """Vérifie que /metrics peut être désactivé via METRICS_ENABLED=false."""
    app = create_app(
        Settings(
            env="dev",
            metrics_enabled=False,
            metrics_token=SecretStr(TEST_TOKEN),
            database_url=None,
        )
    )

    with TestClient(app) as client:
        response = client.get(
            METRICS_PATH, headers={"Authorization": f"Bearer {TEST_TOKEN}"}
        )

    assert response.status_code == HTTPStatus.NOT_FOUND


def test_metrics_tracks_requests_errors_and_health_without_double_counting() -> None:
    """Vérifie le comptage HTTP exact, les erreurs et la gauge PostgreSQL."""
    with patch("app.main.create_engine", return_value=create_engine("sqlite://")):
        app = create_app(
            Settings(
                env="dev",
                database_url="postgresql+psycopg://localhost/emsi_test",
                metrics_token=SecretStr(TEST_TOKEN),
            )
        )

    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}
    with TestClient(app) as client:
        assert client.get(HEALTH_PATH).status_code == HTTPStatus.OK
        assert client.get("/inexistant-123").status_code == HTTPStatus.NOT_FOUND
        assert client.get("/inexistant-456").status_code == HTTPStatus.NOT_FOUND
        response = client.get(METRICS_PATH, headers=headers)

    assert response.status_code == HTTPStatus.OK
    body = response.text

    health_count = _sample_value(
        body,
        'emsi_http_requests_total{endpoint="/health",method="GET",status_code="200"} ',
    )
    unmatched_prefix = (
        "emsi_http_requests_total"
        '{endpoint="unmatched",method="GET",status_code="404"} '
    )
    errors_prefix = (
        "emsi_http_request_errors_total"
        '{endpoint="unmatched",method="GET",status_code="404"} '
    )
    unmatched_404 = _sample_value(body, unmatched_prefix)
    errors_404 = _sample_value(body, errors_prefix)
    db_up = _sample_value(body, "emsi_database_up ")
    in_progress = _sample_value(body, 'emsi_http_requests_in_progress{method="GET"} ')

    assert health_count == 1.0
    assert unmatched_404 == 2.0
    assert errors_404 == 2.0
    assert db_up == 1.0
    assert in_progress == 0.0
    assert 'endpoint="/metrics"' not in body
    assert "/inexistant-123" not in body
    assert "/inexistant-456" not in body
    assert "emsi_http_request_duration_seconds_bucket" in body


def test_metrics_records_database_down_on_failed_health() -> None:
    """Vérifie que emsi_database_up passe à 0 quand /health échoue."""
    app = create_app(
        Settings(
            env="dev",
            database_url=None,
            metrics_token=SecretStr(TEST_TOKEN),
        )
    )
    headers = {"Authorization": f"Bearer {TEST_TOKEN}"}

    with TestClient(app) as client:
        assert client.get(HEALTH_PATH).status_code == HTTPStatus.SERVICE_UNAVAILABLE
        response = client.get(METRICS_PATH, headers=headers)

    assert response.status_code == HTTPStatus.OK
    assert _sample_value(response.text, "emsi_database_up ") == 0.0
    health_error_prefix = (
        "emsi_http_request_errors_total"
        '{endpoint="/health",method="GET",status_code="503"} '
    )
    assert _sample_value(response.text, health_error_prefix) == 1.0


def test_metrics_allows_dev_without_token() -> None:
    """Vérifie l’accès local en ENV=dev lorsque aucun jeton n’est défini."""
    app = create_app(Settings(env="dev", metrics_token=None, database_url=None))

    with TestClient(app) as client:
        response = client.get(METRICS_PATH)

    assert response.status_code == HTTPStatus.OK
    assert "emsi_backend_up 1.0" in response.text
