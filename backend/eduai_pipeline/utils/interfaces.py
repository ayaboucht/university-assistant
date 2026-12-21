"""Cross-cutting utility interfaces."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Mapping


class Logger(ABC):
    """Abstraction for structured logging (Dependency Inversion)."""

    @abstractmethod
    def debug(self, message: str, **context: Any) -> None:
        """Log a debug message."""

    @abstractmethod
    def info(self, message: str, **context: Any) -> None:
        """Log an informational message."""

    @abstractmethod
    def warning(self, message: str, **context: Any) -> None:
        """Log a warning message."""

    @abstractmethod
    def error(self, message: str, **context: Any) -> None:
        """Log an error message."""


class ConfigProvider(ABC):
    """Legacy config access abstraction.

    Prefer config.SettingsProvider for typed settings.
    """

    @abstractmethod
    def get(self, key: str, default: Any = None) -> Any:
        """Return a configuration value by key."""

    @abstractmethod
    def as_mapping(self) -> Mapping[str, Any]:
        """Return the full configuration as a mapping."""
