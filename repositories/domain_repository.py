from __future__ import annotations

import uuid

from sqlalchemy import select, func

from extensions import db

from models.domain import Domain


# ---------------------------
# Domain repository
# ---------------------------

class DomainRepository:

    # ---------------------------
    # List user domains
    # ---------------------------

    @staticmethod
    def list_by_user(
        user_id: uuid.UUID,
    ) -> list[Domain]:

        statement = (

            select(Domain)

            .where(
                Domain.user_id == user_id,
            )

            .order_by(
                Domain.created_at.desc(),
            )

        )

        return list(
            db.session.scalars(statement).all()
        )

    # ---------------------------
    # Get owned domain
    # ---------------------------

    @staticmethod
    def get_by_id(
        domain_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Domain | None:

        statement = select(Domain).where(

            Domain.id == domain_id,

            Domain.user_id == user_id,

        )

        if for_update:

            statement = statement.with_for_update()

        return db.session.scalar(statement)

    # ---------------------------
    # Count user domains
    # ---------------------------

    @staticmethod
    def count_by_user(
        user_id: uuid.UUID,
    ) -> int:

        statement = (

            select(func.count(Domain.id))

            .where(
                Domain.user_id == user_id,
            )

        )

        return int(
            db.session.scalar(statement) or 0
        )

    # ---------------------------
    # Create domain
    # ---------------------------

    @staticmethod
    def create(
        *,
        user_id: uuid.UUID,
        name: str,
    ) -> Domain:

        domain = Domain(

            user_id=user_id,

            name=name,

        )

        db.session.add(domain)

        db.session.flush()

        return domain

    # ---------------------------
    # Delete domain
    # ---------------------------

    @staticmethod
    def delete(
        domain: Domain,
    ) -> None:

        db.session.delete(domain)

        db.session.flush()