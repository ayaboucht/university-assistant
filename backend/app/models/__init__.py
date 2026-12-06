"""Charge les modèles pour enregistrer toutes les tables SQLAlchemy."""

from .base import Base
from .chunk import Chunk
from .conversation import Conversation
from .document import Document, DocumentStatus
from .message import Message, MessageRole
from .microsoft_auth import microsoft_codes, microsoft_flows
from .registration import (
    registration_invitations,
    registration_setup,
    student_registration_codes,
)
from .user import User, UserRole

__all__ = [
    "Base",
    "Chunk",
    "Conversation",
    "Document",
    "DocumentStatus",
    "Message",
    "MessageRole",
    "User",
    "UserRole",
    "microsoft_codes",
    "microsoft_flows",
    "registration_invitations",
    "registration_setup",
    "student_registration_codes",
]
