"""Transmet les demandes d’accès et les identifiants provisoires."""

import ssl
from email.errors import MessageError
from email.headerregistry import Address
from email.message import EmailMessage
from http import HTTPStatus
from smtplib import SMTP, SMTP_SSL

from .config import DEVELOPMENT_ENV, Settings
from .errors import ApiError
from .models import UserRole

SMTP_TIMEOUT_SECONDS = 5
LOCAL_SMTP_HOSTS = {"localhost", "127.0.0.1", "::1"}
LOCAL_FRONTEND_HOSTS = LOCAL_SMTP_HOSTS | {"[::1]"}
MICROSOFT_QUARANTINE_URL = "https://security.microsoft.com/quarantine"


def mail_unavailable() -> ApiError:
    """Signale une indisponibilité sans exposer les paramètres SMTP."""
    return ApiError(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "L’envoi des e-mails est indisponible.",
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


def send_access_request(
    settings: Settings, sender: Address, applicant: Address
) -> None:
    """Informe l’équipe chargée de la boîte e-mail de l’application."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = sender
    message["Reply-To"] = applicant
    message["Subject"] = "Nouvelle demande d’accès à l’Assistant EMSI"
    message.set_content(
        f"Adresse académique demandant un compte : {applicant.addr_spec}\n\n"
        "Pour accepter cette demande, ouvre Comptes dans l’Assistant EMSI, "
        "saisis cette adresse dans « Inviter une personne » et clique "
        "sur « Envoyer les coordonnées ».\n"
    )
    send_mail(settings, message)


def send_credentials(
    settings: Settings,
    sender: Address,
    recipient: Address,
    password: str,
    role: UserRole,
) -> None:
    """Envoie le rôle, le login et le mot de passe provisoire du compte."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = "Tes identifiants de connexion à l’Assistant EMSI"
    role_label = "Administrateur" if role == UserRole.ADMIN else "Étudiant"
    login_instruction = "Ouvre la page de connexion de l’Assistant EMSI."
    if (
        settings.frontend_url.scheme == "https"
        and settings.frontend_url.host not in LOCAL_FRONTEND_HOSTS
    ):
        login_url = f"{str(settings.frontend_url).rstrip('/')}/login"
        login_instruction = f"Connecte-toi sur {login_url}."
    message.set_content(
        "Ton compte pour l’Assistant EMSI a été créé par l’administration.\n\n"
        f"Rôle : {role_label}\n"
        f"Adresse de connexion : {recipient.addr_spec}\n"
        f"Mot de passe provisoire : {password}\n\n"
        f"{login_instruction}\n"
        "Tu devras choisir un nouveau mot de passe dès ta première connexion.\n\n"
        "Les messages de l’Assistant EMSI peuvent être placés en quarantaine "
        f"Microsoft. Consulte {MICROSOFT_QUARANTINE_URL} avec ton compte "
        "académique et demande leur libération si nécessaire.\n"
    )
    send_mail(settings, message)


def send_password_reset(
    settings: Settings,
    sender: Address,
    recipient: Address,
    token: str,
    validity_minutes: int,
) -> None:
    """Transmet le lien à usage unique dans la boîte académique."""
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = "Réinitialisation de ton mot de passe - Assistant EMSI"
    reset_url = f"{str(settings.frontend_url).rstrip('/')}/reset-password#token={token}"
    message.set_content(
        "Tu as demandé à choisir un nouveau mot de passe pour ton compte EMSI.\n\n"
        f"{reset_url}\n\n"
        f"Ce lien est valable {validity_minutes} minutes et s’utilise une seule fois.\n"
        "Si tu n’es pas à l’origine de cette demande, tu peux ignorer ce message.\n\n"
        "Les messages de l’Assistant EMSI peuvent être placés en quarantaine "
        f"Microsoft. Consulte {MICROSOFT_QUARANTINE_URL} avec ton compte académique.\n"
    )
    send_mail(settings, message)


def send_mail(settings: Settings, message: EmailMessage) -> None:
    """Transmet un message au relais SMTP configuré."""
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
