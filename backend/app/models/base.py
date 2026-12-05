"""Base des modèles persistés dans PostgreSQL."""

from enum import StrEnum
from uuid import UUID

from sqlalchemy import Enum, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """Regroupe les métadonnées des tables de l’API."""

    id: Mapped[UUID] = mapped_column(
        primary_key=True, server_default=func.gen_random_uuid()
    )


def enum_column(enum_type: type[StrEnum], name: str) -> Enum:
    """Stocke les valeurs texte d’une énumération avec une contrainte SQL."""
    return Enum(
        enum_type,
        name=name,
        native_enum=False,
        create_constraint=True,
        values_callable=lambda members: [member.value for member in members],
    )
