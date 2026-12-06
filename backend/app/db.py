"""Configuration de la connexion PostgreSQL."""

from collections.abc import Iterator

from fastapi import Request
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError, OperationalError
from sqlalchemy.orm import Session

from .config import Settings
from .errors import database_unavailable

POSTGRES_DRIVER = "postgresql+psycopg"


def database_url(settings: Settings) -> URL:
    """Lit l’URL PostgreSQL et sélectionne le pilote psycopg 3."""
    if not settings.database_url:
        raise ValueError("Renseignez DATABASE_URL dans backend/.env.")

    try:
        url = make_url(settings.database_url)
    except ArgumentError:
        raise ValueError(
            "DATABASE_URL doit contenir une URL PostgreSQL valide."
        ) from None

    if url.drivername == "postgresql":
        return url.set(drivername=POSTGRES_DRIVER)
    if url.drivername != POSTGRES_DRIVER:
        raise ValueError("DATABASE_URL doit utiliser PostgreSQL avec psycopg 3.")
    return url


def get_db(request: Request) -> Iterator[Session]:
    """Fournit une session SQLAlchemy fermée à la fin de la requête."""
    engine = request.app.state.database_engine
    if engine is None:
        raise database_unavailable()

    with Session(engine) as session:
        try:
            yield session
        except OperationalError as error:
            raise database_unavailable() from error
