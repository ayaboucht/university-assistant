"""Configuration interfaces (Dependency Inversion)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Mapping

from config.settings import Settings


class EnvLoader(ABC):
    """Contract for loading environment variables from a .env source."""

    @abstractmethod
    def load(self, path: str | None = None) -> Mapping[str, str]:
        """Load environment key/value pairs."""


class SettingsProvider(ABC):
    """Contract for resolving typed application settings."""

    @abstractmethod
    def get(self) -> Settings:
        """Return the resolved settings instance."""

    @abstractmethod
    def reload(self) -> Settings:
        """Reload and return updated settings."""

    @abstractmethod
    def raw(self) -> Mapping[str, Any]:
        """Return the underlying raw configuration mapping."""
