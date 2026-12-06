"""Normalisation des adresses académiques de l’application."""

from .config import Settings

EMAIL_MAX_LENGTH = 254


def configured_values(values: str) -> set[str]:
    """Lit une liste d’adresses ou de domaines séparés par des virgules."""
    return {item.strip().casefold() for item in values.split(",") if item.strip()}


def academic_email(value: str, settings: Settings) -> str | None:
    """Normalise l’adresse et contrôle son domaine académique."""
    address = value.strip().casefold()
    username, separator, domain = address.partition("@")
    if (
        not username
        or not separator
        or len(address) > EMAIL_MAX_LENGTH
        or any(char.isspace() or ord(char) < 32 for char in address)
        or domain not in configured_values(settings.allowed_domains)
    ):
        return None
    return address
