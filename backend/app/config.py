"""Configuration du backend à partir de l’environnement."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


class Settings(BaseSettings):
    """Charge les paramètres locaux et les variables d’environnement."""

    model_config = SettingsConfigDict(
        env_file=BACKEND_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "prod"
    app_name: str = "Assistant IA EMSI"
    database_url: str | None = None
