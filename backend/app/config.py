"""Configuration du backend à partir de l’environnement."""

from pathlib import Path
from typing import Literal

from pydantic import AnyHttpUrl, Field, SecretStr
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
    dev_login_enabled: bool = False
    app_name: str = "Assistant IA EMSI"
    database_url: str | None = None
    jwt_secret: SecretStr | None = None
    jwt_expire_minutes: int = Field(default=DEFAULT_JWT_EXPIRE_MINUTES, gt=0)
    upload_dir: Path = Path("uploads")
    ms_client_id: str = ""
    ms_tenant_id: str = ""
    ms_client_secret: SecretStr | None = None
    ms_redirect_uri: AnyHttpUrl = AnyHttpUrl(
        "http://localhost:8000/auth/microsoft/callback"
    )
    frontend_url: AnyHttpUrl = AnyHttpUrl("http://127.0.0.1:3000")
    allowed_domains: str = "emsi-edu.ma"
    admin_emails: str = ""
    smtp_host: str = ""
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl", "none"] = "starttls"
    smtp_from: str = ""
    smtp_username: str = ""
    smtp_password: SecretStr | None = None
    rag_enabled: bool = False
    rag_embedder: Literal["sentence_transformer", "hashing"] = "sentence_transformer"
    rag_embedding_model: str = "intfloat/multilingual-e5-small"
    rag_threshold: float | None = None
    rag_top_k: int = 10
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    llm_api_key: SecretStr | None = None
    gemini_api_key: SecretStr | None = None
    llm_model: str = "gemini-3.5-flash-lite"
    metrics_enabled: bool = True
    metrics_token: SecretStr | None = None

    @property
    def dev_login_available(self) -> bool:
        """Indique si les comptes fictifs de test sont autorisés."""
        return self.env == DEVELOPMENT_ENV and self.dev_login_enabled
