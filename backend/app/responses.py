"""Réponses JSON compatibles avec les clients qui demandent un encodage explicite."""

from collections.abc import Mapping

from fastapi.responses import JSONResponse


class Utf8JsonResponse(JSONResponse):
    """Déclare UTF-8 dans l’en-tête HTTP en conservant le type JSON dans OpenAPI."""

    def init_headers(self, headers: Mapping[str, str] | None = None) -> None:
        """Complète le type de contenu JSON après l’initialisation des en-têtes."""
        super().init_headers(headers)
        if self.headers.get("content-type") == self.media_type:
            self.headers["content-type"] = f"{self.media_type}; charset={self.charset}"
