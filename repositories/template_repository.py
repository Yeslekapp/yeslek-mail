from __future__ import annotations

import uuid

from typing import Any

from sqlalchemy import (
    select,
    func,
    or_,
)

from sqlalchemy.orm import load_only

from extensions import db

from models.email_template import EmailTemplate


# ---------------------------
# Template repository
# ---------------------------

class TemplateRepository:

    # ---------------------------
    # List templates
    # ---------------------------

    @staticmethod
    def list_by_user(
        user_id: uuid.UUID,
        search: str = "",
        page: int = 1,
        per_page: int = 25,
        active_only: bool = False,
    ) -> tuple[list[EmailTemplate], int]:

        page = max(1, min(page, 1000))

        per_page = max(
            1,
            min(per_page, 100),
        )

        filters = [
            EmailTemplate.user_id == user_id,
        ]

        if active_only:

            filters.append(
                EmailTemplate.is_active.is_(True)
            )

        if search:

            escaped = (
                search
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )

            pattern = f"%{escaped}%"

            filters.append(
                or_(
                    EmailTemplate.name.ilike(
                        pattern,
                        escape="\\",
                    ),
                    EmailTemplate.subject.ilike(
                        pattern,
                        escape="\\",
                    ),
                )
            )

        total = int(
            db.session.scalar(
                select(
                    func.count(EmailTemplate.id)
                ).where(*filters)
            ) or 0
        )

        statement = (
            select(EmailTemplate)
            .options(
                load_only(
                    EmailTemplate.id,
                    EmailTemplate.name,
                    EmailTemplate.description,
                    EmailTemplate.subject,
                    EmailTemplate.body_format,
                    EmailTemplate.variables,
                    EmailTemplate.is_active,
                    EmailTemplate.created_at,
                    EmailTemplate.updated_at,
                    raiseload=True,
                )
            )
            .where(*filters)
            .order_by(
                EmailTemplate.updated_at.desc(),
                EmailTemplate.id.desc(),
            )
            .offset(
                (page - 1) * per_page
            )
            .limit(per_page)
        )

        return (
            list(
                db.session.scalars(
                    statement
                ).all()
            ),
            total,
        )

    # ---------------------------
    # Get owned template
    # ---------------------------

    @staticmethod
    def get_by_id(
        template_id: uuid.UUID,
        user_id: uuid.UUID,
        for_update: bool = False,
    ) -> EmailTemplate | None:

        statement = (
            select(EmailTemplate)
            .where(
                EmailTemplate.id == template_id,
                EmailTemplate.user_id == user_id,
            )
        )

        if for_update:

            statement = (
                statement.with_for_update()
            )

        return db.session.scalar(
            statement
        )

    # ---------------------------
    # Count templates
    # ---------------------------

    @staticmethod
    def count_by_user(
        user_id: uuid.UUID,
    ) -> int:

        return int(
            db.session.scalar(
                select(
                    func.count(EmailTemplate.id)
                ).where(
                    EmailTemplate.user_id == user_id
                )
            ) or 0
        )

    # ---------------------------
    # Create template
    # ---------------------------

    @staticmethod
    def create(
        **values: Any,
    ) -> EmailTemplate:

        template = EmailTemplate(
            **values
        )

        db.session.add(
            template
        )

        db.session.flush()

        return template

    # ---------------------------
    # Update template
    # ---------------------------

    @staticmethod
    def update(
        template: EmailTemplate,
        values: dict[str, Any],
    ) -> EmailTemplate:

        allowed_fields = {
            "name",
            "description",
            "subject",
            "body_format",
            "body",
            "variables",
            "is_active",
        }

        for key, value in values.items():

            if key not in allowed_fields:

                raise ValueError(
                    "Invalid template field"
                )

            setattr(
                template,
                key,
                value,
            )

        db.session.flush()

        return template

    # ---------------------------
    # Delete template
    # ---------------------------

    @staticmethod
    def delete(
        template: EmailTemplate,
    ) -> None:

        db.session.delete(
            template
        )

        db.session.flush()