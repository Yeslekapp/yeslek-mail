from __future__ import annotations

import uuid

from datetime import datetime, timedelta

from sqlalchemy import select, func, or_

from extensions import db

from models.user import User, utc_now
from models.user_session import UserSession
from models.domain import Domain
from models.api_key import APIKey
from models.email_message import EmailMessage


# ---------------------------
# Administrator repository
# ---------------------------

class AdminRepository:

    STATUSES = (
        "queued",
        "sending",
        "sent",
        "delivered",
        "failed",
        "bounced",
        "uncertain",
    )
    # ---------------------------
    # Individual user resources
    # ---------------------------

    @staticmethod
    def user_resources(
        user_id: uuid.UUID,
    ) -> dict:

        domains = list(

            db.session.scalars(

                select(Domain)

                .where(
                    Domain.user_id == user_id
                )

                .order_by(
                    Domain.name.asc()
                )

                .limit(50)

            ).all()

        )

        api_key_names = list(

            db.session.scalars(

                select(APIKey.name)

                .where(
                    APIKey.user_id == user_id
                )

                .order_by(
                    APIKey.name.asc()
                )

                .limit(50)

            ).all()

        )

        return {

            "domains": [

                {
                    "name": domain.name,

                    "dns_ready": domain.dns_ready,
                }

                for domain in domains

            ],

            "api_keys": api_key_names,

        }
    # ---------------------------
    # Retrieve user
    # ---------------------------

    @staticmethod
    def get_user(
        user_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> User | None:

        statement = select(User).where(

            User.id == user_id,

        ).execution_options(
            populate_existing=True
        )

        if for_update:

            statement = statement.with_for_update()

        return db.session.scalar(statement)

    # ---------------------------
    # Retrieve authenticated session
    # ---------------------------

    @staticmethod
    def lock_session(
        user_id: uuid.UUID,
        token_hash: str,
    ) -> UserSession | None:

        statement = (

            select(UserSession)

            .where(
                UserSession.user_id == user_id,
                UserSession.token_hash == token_hash,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > utc_now(),
            )

            .with_for_update()

            .execution_options(
                populate_existing=True
            )

        )

        return db.session.scalar(statement)

    # ---------------------------
    # Count records
    # ---------------------------

    @staticmethod
    def count(model, *filters) -> int:

        statement = select(
            func.count()
        ).select_from(model)

        if filters:

            statement = statement.where(
                *filters
            )

        return int(
            db.session.scalar(statement) or 0
        )

    # ---------------------------
    # List users
    # ---------------------------

    @classmethod
    def list_users(
        cls,
        *,
        query: str = "",
        role: str = "",
        status: str = "",
        page: int = 1,
        per_page: int = 25,
    ) -> tuple[list[User], int]:

        filters = []

        if query:

            filters.append(

                or_(
                    User.email.icontains(
                        query,
                        autoescape=True,
                    ),
                    User.full_name.icontains(
                        query,
                        autoescape=True,
                    ),
                )

            )

        if role in (
            "user",
            "admin",
            "super_admin",
        ):

            filters.append(User.role == role)

        if status == "active":

            filters.append(
                User.is_active.is_(True)
            )

        elif status == "inactive":

            filters.append(
                User.is_active.is_(False)
            )

        total = cls.count(
            User,
            *filters,
        )

        statement = (

            select(User)

            .where(*filters)

            .order_by(
                User.created_at.desc(),
                User.id,
            )

            .limit(per_page)

            .offset(
                (page - 1) * per_page
            )

        )

        users = list(
            db.session.scalars(statement).all()
        )

        return users, total

    # ---------------------------
    # Email status statistics
    # ---------------------------

    @classmethod
    def email_metrics(
        cls,
        *filters,
    ) -> dict[str, int]:

        result = {
            status: 0
            for status in cls.STATUSES
        }

        statement = (

            select(
                EmailMessage.status,
                func.count(EmailMessage.id),
            )

            .where(*filters)

            .group_by(
                EmailMessage.status
            )

        )

        for status, count in db.session.execute(
            statement
        ):

            if status in result:

                result[status] = int(count)

        return result

    # ---------------------------
    # Global statistics
    # ---------------------------

    @classmethod
    def dashboard_metrics(
        cls,
        month_start: datetime,
    ) -> dict[str, int]:

        emails = cls.email_metrics(

            EmailMessage.created_at >= month_start

        )

        return {

            "users": cls.count(User),

            "active_users": cls.count(
                User,
                User.is_active.is_(True),
            ),

            "administrators": cls.count(
                User,
                User.role.in_(
                    ("admin", "super_admin")
                ),
            ),

            "new_users": cls.count(
                User,
                User.created_at >= month_start,
            ),

            "domains": cls.count(Domain),

            "verified_domains": cls.count(
                Domain,
                Domain.is_verified.is_(True),
                Domain.spf_verified.is_(True),
                Domain.dkim_verified.is_(True),
                Domain.dmarc_verified.is_(True),
            ),

            "api_keys": cls.count(APIKey),

            "emails_month": sum(
                emails.values()
            ),

            "emails_sent": cls.count(
                EmailMessage,
                EmailMessage.sent_at >= month_start,
            ),

            "emails_delivered": emails["delivered"],

            "emails_failed": (
                emails["failed"]
                + emails["bounced"]
            ),

            "emails_pending": (
                emails["queued"]
                + emails["sending"]
            ),

            "emails_uncertain": emails["uncertain"],

        }

    # ---------------------------
    # Seven-day sending activity
    # ---------------------------

    @staticmethod
    def activity(
        start: datetime,
        end: datetime,
    ) -> list[dict]:

        bucket = func.date_trunc(

            "day",

            func.timezone(
                "UTC",
                EmailMessage.sent_at,
            ),

        ).label("bucket")

        statement = (

            select(
                bucket,
                func.count(EmailMessage.id),
            )

            .where(
                EmailMessage.sent_at >= start,
                EmailMessage.sent_at < end,
            )

            .group_by(bucket)

            .order_by(bucket)

        )

        counts = {

            day.date(): int(total)

            for day, total in db.session.execute(
                statement
            )

        }

        return [

            {
                "label": (
                    start + timedelta(days=index)
                ).strftime("%d/%m"),

                "sent": counts.get(
                    (
                        start + timedelta(days=index)
                    ).date(),
                    0,
                ),
            }

            for index in range(7)

        ]

    # ---------------------------
    # Individual user statistics
    # ---------------------------

    @classmethod
    def user_metrics(
        cls,
        user_id: uuid.UUID,
    ) -> dict[str, int]:

        emails = cls.email_metrics(
            EmailMessage.user_id == user_id
        )

        return {

            "domains": cls.count(
                Domain,
                Domain.user_id == user_id,
            ),

            "api_keys": cls.count(
                APIKey,
                APIKey.user_id == user_id,
            ),

            "total_emails": sum(
                emails.values()
            ),

            "emails_sent": cls.count(
                EmailMessage,
                EmailMessage.user_id == user_id,
                EmailMessage.sent_at.is_not(None),
            ),

            "emails_delivered": emails["delivered"],

            "emails_failed": (
                emails["failed"]
                + emails["bounced"]
            ),

            "emails_pending": (
                emails["queued"]
                + emails["sending"]
            ),

            "emails_uncertain": emails["uncertain"],

        }