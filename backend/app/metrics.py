"""Métriques Prometheus et instrumentation HTTP du backend FastAPI."""

from hmac import compare_digest
from http import HTTPStatus
from time import perf_counter

from fastapi import FastAPI, Request, Response
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    GCCollector,
    Histogram,
    PlatformCollector,
    ProcessCollector,
    generate_latest,
)
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .config import DEVELOPMENT_ENV, Settings
from .errors import ApiError

METRICS_PATH = "/metrics"
UNMATCHED_ENDPOINT = "unmatched"
HTTP_ERROR_STATUS_THRESHOLD = 400
DURATION_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


class ApiMetrics:
    """Regroupe le registre Prometheus et les métriques HTTP du backend."""

    def __init__(self) -> None:
        """Initialise un registre isolé avec des labels à faible cardinalité."""
        self.registry = CollectorRegistry(auto_describe=True)
        ProcessCollector(registry=self.registry)
        PlatformCollector(registry=self.registry)
        GCCollector(registry=self.registry)

        self.requests_total = Counter(
            "emsi_http_requests_total",
            "Nombre total de requêtes HTTP traitées par l’API.",
            ["method", "endpoint", "status_code"],
            registry=self.registry,
        )
        self.errors_total = Counter(
            "emsi_http_request_errors_total",
            "Nombre total de réponses HTTP en erreur (statut >= 400).",
            ["method", "endpoint", "status_code"],
            registry=self.registry,
        )
        self.request_duration_seconds = Histogram(
            "emsi_http_request_duration_seconds",
            "Durée de traitement des requêtes HTTP en secondes.",
            ["method", "endpoint"],
            buckets=DURATION_BUCKETS,
            registry=self.registry,
        )
        self.requests_in_progress = Gauge(
            "emsi_http_requests_in_progress",
            "Nombre de requêtes HTTP actuellement en cours.",
            ["method"],
            registry=self.registry,
        )
        self.backend_up = Gauge(
            "emsi_backend_up",
            "Indique si le processus backend FastAPI est actif (1 = actif).",
            registry=self.registry,
        )
        self.database_up = Gauge(
            "emsi_database_up",
            "Résultat de la dernière vérification PostgreSQL sur /health (1 = OK).",
            registry=self.registry,
        )
        self.backend_up.set(1)
        self.database_up.set(0)

    def render(self) -> Response:
        """Sérialise les métriques au format d’exposition Prometheus."""
        return Response(
            content=generate_latest(self.registry),
            media_type=CONTENT_TYPE_LATEST,
        )


def _route_template(scope: Scope) -> str:
    """Retourne le modèle de route FastAPI afin d’éviter la haute cardinalité."""
    route = scope.get("route")
    path = getattr(route, "path", None)
    if isinstance(path, str) and path:
        return path
    return UNMATCHED_ENDPOINT


class PrometheusMiddleware:
    """Middleware ASGI léger mesurant les requêtes HTTP sans double comptage."""

    def __init__(self, app: ASGIApp, metrics: ApiMetrics) -> None:
        """Conserve l’application aval et le conteneur de métriques."""
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Instrumente chaque requête HTTP sauf l’endpoint de scraping /metrics."""
        if scope["type"] != "http" or scope.get("path") == METRICS_PATH:
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "UNKNOWN")).upper()
        status_code = HTTPStatus.INTERNAL_SERVER_ERROR.value
        start = perf_counter()
        self.metrics.requests_in_progress.labels(method=method).inc()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            duration = perf_counter() - start
            endpoint = _route_template(scope)
            status_label = str(status_code)
            self.metrics.requests_in_progress.labels(method=method).dec()
            self.metrics.requests_total.labels(
                method=method,
                endpoint=endpoint,
                status_code=status_label,
            ).inc()
            self.metrics.request_duration_seconds.labels(
                method=method,
                endpoint=endpoint,
            ).observe(duration)
            if status_code >= HTTP_ERROR_STATUS_THRESHOLD:
                self.metrics.errors_total.labels(
                    method=method,
                    endpoint=endpoint,
                    status_code=status_label,
                ).inc()


def _configured_metrics_token(settings: Settings) -> str:
    """Retourne le jeton de scraping nettoyé ou une chaîne vide."""
    if settings.metrics_token is None:
        return ""
    return settings.metrics_token.get_secret_value().strip()


def _authorize_metrics_request(request: Request, settings: Settings) -> None:
    """Protège /metrics contre toute exposition publique non autorisée."""
    if not settings.metrics_enabled:
        raise ApiError(
            HTTPStatus.NOT_FOUND,
            "La route demandée est introuvable.",
            "NOT_FOUND",
        )

    expected_token = _configured_metrics_token(settings)
    if expected_token:
        header = request.headers.get("Authorization", "")
        scheme, _, provided = header.partition(" ")
        if scheme.lower() != "bearer" or not compare_digest(
            provided.strip(), expected_token
        ):
            raise ApiError(
                HTTPStatus.UNAUTHORIZED,
                "Un jeton de monitoring valide est requis.",
                "METRICS_AUTH_REQUIRED",
                {"WWW-Authenticate": "Bearer"},
            )
        return

    if settings.env != DEVELOPMENT_ENV:
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "L’accès aux métriques exige METRICS_TOKEN hors environnement dev.",
            "METRICS_ACCESS_DENIED",
        )


def install_metrics(application: FastAPI, settings: Settings) -> ApiMetrics:
    """Configure le middleware et la route protégée GET /metrics sur l’API."""
    metrics = ApiMetrics()
    application.state.metrics = metrics
    application.add_middleware(PrometheusMiddleware, metrics=metrics)

    @application.get(METRICS_PATH, include_in_schema=False)
    def metrics_endpoint(request: Request) -> Response:
        """Expose les métriques Prometheus au scraper autorisé."""
        _authorize_metrics_request(request, settings)
        return metrics.render()

    return metrics
