"""Tests unitaires de validation et d’envoi SMTP des codes d’inscription."""

from email.headerregistry import Address
from http import HTTPStatus
from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from app.config import Settings
from app.errors import ApiError
from app.registration_mail import mail_sender, send_registration_code


def _smtp_settings(**overrides: object) -> Settings:
    """Construit une configuration SMTP de test sans lire backend/.env."""
    defaults: dict[str, object] = {
        "env": "prod",
        "smtp_host": "smtp.emsi-edu.ma",
        "smtp_port": 587,
        "smtp_security": "starttls",
        "smtp_from": "assistant@emsi-edu.ma",
        "smtp_username": "assistant@emsi-edu.ma",
        "smtp_password": SecretStr("secret-smtp-pass"),
    }
    defaults.update(overrides)
    return Settings(**defaults)


@pytest.mark.parametrize(
    "overrides",
    [
        {"smtp_host": ""},
        {"smtp_from": ""},
        {
            "env": "prod",
            "smtp_host": "127.0.0.1",
            "smtp_security": "none",
            "smtp_username": "",
        },
        {
            "env": "dev",
            "smtp_host": "smtp.emsi-edu.ma",
            "smtp_security": "none",
            "smtp_username": "",
        },
        {
            "env": "dev",
            "smtp_host": "127.0.0.1",
            "smtp_security": "none",
            "smtp_username": "user",
        },
        {"smtp_username": "user", "smtp_password": None},
        {"smtp_from": "adresse-invalide"},
        {"smtp_from": "sansdomaine@"},
    ],
)
def test_mail_sender_rejects_incomplete_or_unsafe_configuration(
    overrides: dict[str, object],
) -> None:
    """Refuse les configurations SMTP incomplètes ou non sécurisées."""
    settings = _smtp_settings(**overrides)
    with pytest.raises(ApiError) as exc_info:
        mail_sender(settings)

    assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert exc_info.value.body.code == "REGISTRATION_MAIL_UNAVAILABLE"


def test_mail_sender_returns_valid_sender_address() -> None:
    """Retourne l’adresse expéditrice lorsque la configuration SMTP est valide."""
    sender = mail_sender(_smtp_settings())
    assert sender == Address(addr_spec="assistant@emsi-edu.ma")


def test_send_registration_code_uses_starttls_and_authenticates(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Envoie le code via STARTTLS avec authentification SMTP."""
    client = MagicMock()
    client.__enter__.return_value = client
    smtp_factory = MagicMock(return_value=client)
    monkeypatch.setattr("app.registration_mail.SMTP", smtp_factory)

    settings = _smtp_settings(smtp_security="starttls")
    sender = mail_sender(settings)
    recipient = Address(addr_spec="etudiant@emsi-edu.ma")

    send_registration_code(settings, sender, recipient, "code-123456")

    smtp_factory.assert_called_once_with("smtp.emsi-edu.ma", 587, timeout=5)
    client.starttls.assert_called_once()
    client.login.assert_called_once_with("assistant@emsi-edu.ma", "secret-smtp-pass")
    client.send_message.assert_called_once()
    sent_message = client.send_message.call_args.args[0]
    assert "code-123456" in sent_message.get_content()


def test_send_registration_code_uses_ssl_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Utilise SMTP_SSL lorsque smtp_security vaut ssl."""
    client = MagicMock()
    client.__enter__.return_value = client
    ssl_factory = MagicMock(return_value=client)
    monkeypatch.setattr("app.registration_mail.SMTP_SSL", ssl_factory)

    settings = _smtp_settings(
        smtp_port=465,
        smtp_security="ssl",
        smtp_username="",
        smtp_password=None,
    )
    sender = mail_sender(settings)
    recipient = Address(addr_spec="etudiant@emsi-edu.ma")

    send_registration_code(settings, sender, recipient, "code-ssl")

    ssl_factory.assert_called_once_with(
        "smtp.emsi-edu.ma",
        465,
        context=ssl_factory.call_args.kwargs["context"],
        timeout=5,
    )
    client.starttls.assert_not_called()
    client.login.assert_not_called()
    client.send_message.assert_called_once()


def test_send_registration_code_maps_oserror_to_service_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Convertit une panne réseau SMTP en erreur 503 contrôlée."""
    monkeypatch.setattr(
        "app.registration_mail.SMTP",
        MagicMock(side_effect=OSError("Connexion refusée")),
    )

    settings = _smtp_settings(
        env="dev",
        smtp_host="127.0.0.1",
        smtp_port=1025,
        smtp_security="none",
        smtp_username="",
        smtp_password=None,
    )
    sender = mail_sender(settings)
    recipient = Address(addr_spec="etudiant@emsi-edu.ma")

    with pytest.raises(ApiError) as exc_info:
        send_registration_code(settings, sender, recipient, "code-fail")

    assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
    assert exc_info.value.body.code == "REGISTRATION_MAIL_UNAVAILABLE"
