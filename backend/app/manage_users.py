"""Crée un compte académique depuis un terminal de l’équipe."""

import argparse
import sys
from getpass import getpass

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .config import Settings
from .db import database_url
from .local_accounts import create_local_account
from .models import UserRole
from .passwords import PASSWORD_MIN_LENGTH


def main(argv: list[str] | None = None) -> int:
    """Lit le mot de passe dans le terminal et enregistre le compte."""
    parser = argparse.ArgumentParser(description="Crée un compte académique local.")
    parser.add_argument("--email", required=True, help="Adresse académique du compte")
    parser.add_argument(
        "--role", type=UserRole, choices=list(UserRole), default=UserRole.STUDENT
    )
    parser.add_argument("--name", help="Nom complet")
    parser.add_argument("--first-name", help="Prénom")
    options = parser.parse_args(argv)

    settings = Settings()
    if academic_email(options.email, settings) is None:
        parser.error("Saisis une adresse académique autorisée.")
    if not sys.stdin.isatty():
        parser.error("Ouvre un terminal interactif pour saisir le mot de passe.")

    try:
        password = getpass(
            f"Mot de passe de l'assistant ({PASSWORD_MIN_LENGTH} caractères minimum) : "
        )
        if password != getpass("Confirme le mot de passe : "):
            parser.error("Les deux saisies du mot de passe doivent être identiques.")
        engine = create_engine(database_url(settings), hide_parameters=True)
        try:
            with Session(engine) as session, session.begin():
                create_local_account(
                    session,
                    settings,
                    email=options.email,
                    password=password,
                    role=options.role,
                    name=options.name,
                    first_name=options.first_name,
                )
        finally:
            engine.dispose()
    except (KeyboardInterrupt, EOFError):
        print("\nCréation annulée.", file=sys.stderr)
        return 1
    except ValueError as error:
        print(str(error), file=sys.stderr)
        return 1
    except SQLAlchemyError:
        print(
            "Impossible de créer le compte. Vérifie PostgreSQL et les migrations.",
            file=sys.stderr,
        )
        return 1

    print(f"Compte créé avec le rôle {options.role.value}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
