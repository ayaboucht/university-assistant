"""Envoie les codes d’inscription à une boîte académique."""

import ssl
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from http import HTTPStatus
from smtplib import SMTP, SMTP_SSL

from .config import DEVELOPMENT_ENV, Settings
from .errors import ApiError

SMTP_TIMEOUT_SECONDS = 5
LOCAL_SMTP_HOSTS = {"localhost", "127.0.0.1", "::1"}


def mail_unavailable() -> ApiError:
    """Signale une indisponibilité sans exposer les paramètres SMTP."""
    return ApiError(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "L’envoi des codes par e-mail est indisponible.",
        "REGISTRATION_MAIL_UNAVAILABLE",
    )


def mail_sender(settings: Settings) -> Address:
    """Vérifie la configuration du relais avant toute tentative d’envoi."""
    if not settings.smtp_host or not settings.smtp_from:
        raise mail_unavailable()
    if settings.smtp_security == "none" and (
        settings.env != DEVELOPMENT_ENV
        or settings.smtp_host not in LOCAL_SMTP_HOSTS
        or settings.smtp_username
    ):
        raise mail_unavailable()
    if settings.smtp_username and not settings.smtp_password:
        raise mail_unavailable()
    try:
        sender = Address(addr_spec=settings.smtp_from)
    except (MessageError, ValueError) as error:
        raise mail_unavailable() from error
    if not sender.username or not sender.domain:
        raise mail_unavailable()
    return sender


def send_registration_code(
    settings: Settings, sender: Address, recipient: Address, code: str
) -> None:
    """Envoie le code sans transmettre des identifiants SMTP en clair."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = "Ton code d’inscription à l’Assistant EMSI"
    message.set_content(
        f"Copie ce code dans la page d’inscription à l’Assistant EMSI :\n\n{code}\n\n"
        "Ce code est à usage unique et expire après 15 minutes.\n"
        "Si tu n’as pas demandé ce code, tu peux ignorer ce message.\n"
    )

    tls = ssl.create_default_context()
    connection = (settings.smtp_host, settings.smtp_port)
    try:
        client = (
            SMTP_SSL(*connection, context=tls, timeout=SMTP_TIMEOUT_SECONDS)
            if settings.smtp_security == "ssl"
            else SMTP(*connection, timeout=SMTP_TIMEOUT_SECONDS)
        )
        with client:
            if settings.smtp_security == "starttls":
                client.starttls(context=tls)
            if settings.smtp_username:
                password = settings.smtp_password
                assert password is not None
                client.login(settings.smtp_username, password.get_secret_value())
            client.send_message(message)
    except OSError as error:
        raise mail_unavailable() from error
