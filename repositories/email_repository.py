from __future__ import annotations

import uuid

from sqlalchemy import select

from extensions import db

from models.email_message import EmailMessage
from models.email_attachment import EmailAttachment


# ---------------------------
# Email repository
# ---------------------------

class EmailRepository:

    @staticmethod
    def get_by_id(
        message_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> EmailMessage | None:

        statement = select(EmailMessage).where(
            EmailMessage.id == message_id
        )

        if for_update:
            statement = statement.with_for_update()

        return db.session.scalar(statement)

    @staticmethod
    def get_owned(
        message_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> EmailMessage | None:

        return db.session.scalar(
            select(EmailMessage).where(
                EmailMessage.id == message_id,
                EmailMessage.user_id == user_id,
            )
        )

    @staticmethod
    def get_by_idempotency(
        user_id: uuid.UUID,
        idempotency_key: str,
    ) -> EmailMessage | None:

        return db.session.scalar(
            select(EmailMessage).where(
                EmailMessage.user_id == user_id,
                EmailMessage.idempotency_key == idempotency_key,
            )
        )

    @staticmethod
    def list_by_user(
        user_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
    ) -> list[EmailMessage]:

        return list(
            db.session.scalars(
                select(EmailMessage)
                .where(
                    EmailMessage.user_id == user_id
                )
                .order_by(
                    EmailMessage.created_at.desc()
                )
                .limit(max(1, min(limit, 100)))
                .offset(max(0, offset))
            ).all()
        )

    @staticmethod
    def create(**values) -> EmailMessage:

        message = EmailMessage(**values)

        db.session.add(message)
        db.session.flush()

        return message

    @staticmethod
    def add_attachment(
        message_id: uuid.UUID,
        **values,
    ) -> EmailAttachment:

        attachment = EmailAttachment(
            email_message_id=message_id,
            **values,
        )

        db.session.add(attachment)
        db.session.flush()

        return attachment