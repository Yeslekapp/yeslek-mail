from __future__ import annotations

import uuid

from datetime import datetime

from sqlalchemy import select, func

from extensions import db

from models.email_message import EmailMessage


# ---------------------------
# Statistics repository
# ---------------------------

class StatisticsRepository:

    STATUSES = (
        "queued",
        "sending",
        "sent",
        "delivered",
        "failed",
        "bounced",
        "uncertain",
    )

    @staticmethod
    def filters(
        user_id: uuid.UUID,
        start: datetime,
        end: datetime,
    ) -> tuple:

        return (
            EmailMessage.user_id == user_id,
            EmailMessage.created_at >= start,
            EmailMessage.created_at < end,
        )

    @classmethod
    def metrics(
        cls,
        user_id: uuid.UUID,
        start: datetime,
        end: datetime,
    ) -> dict[str, int]:

        statement = (
            select(
                EmailMessage.status,
                func.count(EmailMessage.id),
            )
            .where(*cls.filters(user_id, start, end))
            .group_by(EmailMessage.status)
        )

        result = {
            status: 0
            for status in cls.STATUSES
        }

        for status, count in db.session.execute(statement):

            if status in result:

                result[status] = int(count)

        return result

    @classmethod
    def activity(
        cls,
        user_id: uuid.UUID,
        start: datetime,
        end: datetime,
        interval: str = "day",
    ) -> list[dict]:

        if interval not in ("day", "month", "year"):

            raise ValueError("Invalid statistics interval")

        bucket = func.date_trunc(
            interval,
            func.timezone(
                "UTC",
                EmailMessage.created_at,
            ),
        ).label("bucket")

        statement = (
            select(
                bucket,
                EmailMessage.status,
                func.count(EmailMessage.id),
            )
            .where(*cls.filters(user_id, start, end))
            .group_by(bucket, EmailMessage.status)
            .order_by(bucket)
        )

        return [
            {
                "date": date.date().isoformat(),
                "status": status,
                "count": int(count),
            }
            for date, status, count
            in db.session.execute(statement)
        ]

    @classmethod
    def domains(
        cls,
        user_id: uuid.UUID,
        start: datetime,
        end: datetime,
    ) -> list[dict]:

        domain = func.lower(
            func.split_part(
                EmailMessage.sender_email,
                "@",
                2,
            )
        ).label("domain")

        statement = (
            select(
                domain,
                EmailMessage.status,
                func.count(EmailMessage.id),
            )
            .where(*cls.filters(user_id, start, end))
            .group_by(domain, EmailMessage.status)
            .order_by(domain)
        )

        return [
            {
                "domain": name,
                "status": status,
                "count": int(count),
            }
            for name, status, count
            in db.session.execute(statement)
        ]

    @classmethod
    def sources(
        cls,
        user_id: uuid.UUID,
        start: datetime,
        end: datetime,
    ) -> list[dict]:

        statement = (
            select(
                EmailMessage.source,
                EmailMessage.status,
                func.count(EmailMessage.id),
            )
            .where(*cls.filters(user_id, start, end))
            .group_by(
                EmailMessage.source,
                EmailMessage.status,
            )
        )

        return [
            {
                "source": source,
                "status": status,
                "count": int(count),
            }
            for source, status, count
            in db.session.execute(statement)
        ]