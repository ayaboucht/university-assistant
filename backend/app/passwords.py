"""Hachage et validation des mots de passe de l’assistant."""

from secrets import token_urlsafe
from unicodedata import normalize

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

PASSWORD_MIN_LENGTH = 15
PASSWORD_MAX_LENGTH = 128

password_hasher = PasswordHasher(time_cost=2, memory_cost=19 * 1024, parallelism=1)
DUMMY_HASH = password_hasher.hash(token_urlsafe(32))


def hash_password(password: str) -> str:
    """Hache un nouveau mot de passe avec Argon2id."""
    normalized = normalize("NFC", password)
    if (
        not normalized.strip()
        or not PASSWORD_MIN_LENGTH <= len(normalized) <= PASSWORD_MAX_LENGTH
    ):
        raise ValueError(
            f"Choisis un mot de passe de {PASSWORD_MIN_LENGTH} à "
            f"{PASSWORD_MAX_LENGTH} caractères."
        )
    return password_hasher.hash(normalized)


def verify_password(password: str, saved_hash: str | None) -> bool:
    """Vérifie un mot de passe avec le même travail pour un compte inconnu."""
    try:
        password_hasher.verify(saved_hash or DUMMY_HASH, normalize("NFC", password))
    except (VerificationError, InvalidHashError):
        return False
    return saved_hash is not None
