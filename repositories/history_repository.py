from __future__ import annotations

import uuid

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Text,
    cast,
    func,
    or_,
    select,
)

from sqlalchemy.orm import (
    load_only,
    selectinload,
    raiseload,
)

from extensions import db

from models.email_message import EmailMessage
from models.email_attachment import EmailAttachment


# ---------------------------
# History repository
# ---------------------------

class HistoryRepository:

    # ---------------------------
    # Build filters
    # ---------------------------

    @staticmethod
    def _build_filters(
        user_id: uuid.UUID,
        search: str = "",
        status: str = "",
        source: str = "",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> list[Any]:

        filters = [
            EmailMessage.user_id == user_id,
        ]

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
                    EmailMessage.subject.ilike(
                        pattern,
                        escape="\\",
                    ),
                    EmailMessage.sender_email.ilike(
                        pattern,
                        escape="\\",
                    ),
                    cast(
                        EmailMessage.recipients,
                        Text,
                    ).ilike(
                        pattern,
                        escape="\\",
                    ),
                    cast(
                        EmailMessage.id,
                        Text,
                    ).ilike(
                        pattern,
                        escape="\\",
                    ),
                )
            )

        if status:

            filters.append(
                EmailMessage.status == status
            )

        if source:

            filters.append(
                EmailMessage.source == source
            )

        if date_from is not None:

            filters.append(
                EmailMessage.created_at >= date_from
            )

        if date_to is not None:

            filters.append(
                EmailMessage.created_at < date_to
            )

        return filters

    # ---------------------------
    # Paginated email history
    # ---------------------------

    @classmethod
    def list_by_user(
        cls,
        user_id: uuid.UUID,
        page: int = 1,
        per_page: int = 25,
        search: str = "",
        status: str = "",
        source: str = "",
        date_from: datetime | None = None,
        date_to: datetime | None = None,
    ) -> tuple[list[EmailMessage], int]:

        page = max(1, min(page, 10000))

        per_page = max(
            1,
            min(per_page, 100),
        )

        filters = cls._build_filters(
            user_id=user_id,
            search=search,
            status=status,
            source=source,
            date_from=date_from,
            date_to=date_to,
        )

        count_statement = (
            select(func.count(EmailMessage.id))
            .where(*filters)
        )

        total = int(
            db.session.scalar(
                count_statement
            ) or 0
        )

        statement = (
            select(EmailMessage)
            .options(
                load_only(
                    EmailMessage.id,
                    EmailMessage.sender_email,
                    EmailMessage.sender_name,
                    EmailMessage.recipients,
                    EmailMessage.subject,
                    EmailMessage.status,
                    EmailMessage.source,
                    EmailMessage.created_at,
                    EmailMessage.content_deleted_at,
                    raiseload=True,
                ),
                raiseload(
                    EmailMessage.attachments
                ),
            )
            .where(*filters)
            .order_by(
                EmailMessage.created_at.desc(),
                EmailMessage.id.desc(),
            )
            .offset(
                (page - 1) * per_page
            )
            .limit(per_page)
        )

        messages = list(
            db.session.scalars(
                statement
            ).all()
        )

        return messages, total

    # ---------------------------
    # Get owned email
    # ---------------------------

    @staticmethod
    def get_by_id(
        message_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> EmailMessage | None:

        statement = (
            select(EmailMessage)
            .options(
                selectinload(
                    EmailMessage.attachments
                ).load_only(
                    EmailAttachment.id,
                    EmailAttachment.filename,
                    EmailAttachment.content_type,
                    EmailAttachment.size,
                    EmailAttachment.created_at,
                    raiseload=True,
                )
            )
            .where(
                EmailMessage.id == message_id,
                EmailMessage.user_id == user_id,
            )
        )

        return db.session.scalar(
            statement
        )

    # ---------------------------
    # Count emails by status
    # ---------------------------

    @staticmethod
    def count_by_status(
        user_id: uuid.UUID,
    ) -> dict[str, int]:

        statement = (
            select(
                EmailMessage.status,
                func.count(EmailMessage.id),
            )
            .where(
                EmailMessage.user_id == user_id
            )
            .group_by(
                EmailMessage.status
            )
        )

        rows = db.session.execute(
            statement
        ).all()

        return {
            status: int(total)
            for status, total in rows
        }