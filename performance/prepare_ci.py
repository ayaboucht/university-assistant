"""Préparation des comptes pour les tests de performance CI."""

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import database_url
from app.local_accounts import create_local_account
from app.models import UserRole


def main():
    settings = Settings()
    engine = create_engine(
        database_url(settings),
        hide_parameters=True,
    )

    try:
        with Session(engine) as session, session.begin():
            create_local_account(
                session,
                settings,
                email="ci-admin@emsi-edu.ma",
                password=os.environ["CI_ADMIN_PASSWORD"],
                role=UserRole.ADMIN,
            )

            create_local_account(
                session,
                settings,
                email="ci-student@emsi-edu.ma",
                password=os.environ["CI_STUDENT_PASSWORD"],
                role=UserRole.STUDENT,
            )

        print("Comptes de test CI créés avec succès.")

    finally:
        engine.dispose()


if __name__ == "__main__":
    main()