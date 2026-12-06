"""Configuration du backend à partir de l’environnement."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
DEVELOPMENT_ENV = "dev"
DEFAULT_JWT_EXPIRE_MINUTES = 480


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
    jwt_secret: SecretStr | None = None
    jwt_expire_minutes: int = Field(default=DEFAULT_JWT_EXPIRE_MINUTES, gt=0)
    upload_dir: Path = Path("uploads")
