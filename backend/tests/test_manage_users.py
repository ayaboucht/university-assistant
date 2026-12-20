"""Tests unitaires de la commande CLI de création de comptes locaux."""

import sys
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import manage_users
from app.config import Settings
from app.models import User, UserRole


def _patch_cli_environment(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
    passwords: list[str] | None = None,
) -> None:
    """Configure un terminal interactif simulé et une base en mémoire."""
    monkeypatch.setattr(manage_users, "Settings", lambda: settings)
    monkeypatch.setattr(manage_users, "database_url", lambda _settings: "sqlite://")
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)

    engine_wrapper = MagicMock()
    engine_wrapper.dispose = MagicMock()
    monkeypatch.setattr(
        manage_users, "create_engine", lambda *_args, **_kwargs: db_engine
    )
    monkeypatch.setattr(db_engine, "dispose", lambda: None)

    if passwords is not None:
        answers = iter(passwords)
        monkeypatch.setattr(manage_users, "getpass", lambda _prompt: next(answers))


def test_manage_users_creates_account_successfully(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Crée un compte académique valide depuis le CLI."""
    _patch_cli_environment(
        monkeypatch, settings, db_engine, ["MotDePasse123!", "MotDePasse123!"]
    )

    exit_code = manage_users.main(
        [
            "--email",
            "cli.student@emsi-edu.ma",
            "--role",
            "admin",
            "--name",
            "Nom Test",
            "--first-name",
            "Prénom",
        ]
    )

    assert exit_code == 0
    assert "Compte créé avec le rôle admin." in capsys.readouterr().out

    with Session(db_engine) as session:
        created = session.scalar(
            select(User).where(User.email == "cli.student@emsi-edu.ma")
        )
        assert created is not None
        assert created.role == UserRole.ADMIN
        assert created.name == "Nom Test"
        assert created.first_name == "Prénom"


def test_manage_users_rejects_non_academic_email(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
) -> None:
    """Refuse une adresse hors domaines académiques autorisés."""
    _patch_cli_environment(monkeypatch, settings, db_engine)

    with pytest.raises(SystemExit) as exc_info:
        manage_users.main(["--email", "externe@gmail.com"])

    assert exc_info.value.code == 2


def test_manage_users_requires_interactive_terminal(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
) -> None:
    """Refuse l’exécution si stdin n’est pas un terminal interactif."""
    _patch_cli_environment(monkeypatch, settings, db_engine)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)

    with pytest.raises(SystemExit) as exc_info:
        manage_users.main(["--email", "etudiant@emsi-edu.ma"])

    assert exc_info.value.code == 2


def test_manage_users_rejects_mismatched_passwords(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
) -> None:
    """Refuse deux saisies de mot de passe différentes."""
    _patch_cli_environment(
        monkeypatch, settings, db_engine, ["MotDePasse123!", "AutreMotDePasse123!"]
    )

    with pytest.raises(SystemExit) as exc_info:
        manage_users.main(["--email", "etudiant@emsi-edu.ma"])

    assert exc_info.value.code == 2


def test_manage_users_handles_keyboard_interrupt(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Retourne le code 1 proprement si l’utilisateur annule la saisie."""
    _patch_cli_environment(monkeypatch, settings, db_engine)
    monkeypatch.setattr(
        manage_users, "getpass", MagicMock(side_effect=KeyboardInterrupt)
    )

    exit_code = manage_users.main(["--email", "etudiant@emsi-edu.ma"])

    assert exit_code == 1
    assert "Création annulée." in capsys.readouterr().err


def test_manage_users_handles_duplicate_or_weak_password_value_error(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Affiche l’erreur métier si le mot de passe est trop court."""
    _patch_cli_environment(monkeypatch, settings, db_engine, ["court", "court"])

    exit_code = manage_users.main(["--email", "etudiant@emsi-edu.ma"])

    assert exit_code == 1
    assert capsys.readouterr().err.strip() != ""


def test_manage_users_handles_database_error(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    db_engine: Engine,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Affiche un message clair en cas d’erreur PostgreSQL."""
    _patch_cli_environment(
        monkeypatch, settings, db_engine, ["MotDePasse123!", "MotDePasse123!"]
    )
    monkeypatch.setattr(
        manage_users,
        "create_local_account",
        MagicMock(side_effect=SQLAlchemyError("DB down")),
    )

    exit_code = manage_users.main(["--email", "etudiant@emsi-edu.ma"])

    assert exit_code == 1
    assert "Impossible de créer le compte." in capsys.readouterr().err
