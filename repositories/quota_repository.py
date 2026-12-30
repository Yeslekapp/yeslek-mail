from __future__ import annotations

import uuid

from datetime import date

from sqlalchemy import select, or_, and_

from extensions import db

from models.email_quota import (
    EmailQuota,
    EmailQuotaUsage,
)


# ---------------------------
# Email quota repository
# ---------------------------

class QuotaRepository:

    # ---------------------------
    # Individual quota
    # ---------------------------

    @staticmethod
    def get(
        user_id: uuid.UUID,
    ) -> EmailQuota | None:

        return db.session.get(

            EmailQuota,

            user_id,

        )

    @staticmethod
    def set_limits(
        user_id: uuid.UUID,
        daily_limit: int,
        monthly_limit: int,
    ) -> EmailQuota:

        quota = QuotaRepository.get(
            user_id
        )

        if quota is None:

            quota = EmailQuota(
                user_id=user_id,
            )

            db.session.add(quota)

        quota.daily_limit = daily_limit

        quota.monthly_limit = monthly_limit

        return quota

    # ---------------------------
    # Retrieve period consumption
    # ---------------------------

    @staticmethod
    def get_usage(
        user_id: uuid.UUID,
        period: str,
        period_start: date,
    ) -> EmailQuotaUsage | None:

        return db.session.get(

            EmailQuotaUsage,

            (
                user_id,
                period,
                period_start,
            ),

        )

    # ---------------------------
    # Increment consumption
    # ---------------------------

    @staticmethod
    def increment(
        user_id: uuid.UUID,
        period: str,
        period_start: date,
        amount: int,
    ) -> None:

        # The caller must hold the user's
        # PostgreSQL row lock.

        usage = QuotaRepository.get_usage(

            user_id,

            period,

            period_start,

        )

        if usage is None:

            usage = EmailQuotaUsage(

                user_id=user_id,

                period=period,

                period_start=period_start,

                used=amount,

            )

            db.session.add(usage)

        else:

            usage.used += amount

    # ---------------------------
    # Batch quota retrieval
    # ---------------------------

    @staticmethod
    def list_limits(
        user_ids: list[uuid.UUID],
    ) -> list[EmailQuota]:

        if not user_ids:

            return []

        return list(

            db.session.scalars(

                select(EmailQuota).where(

                    EmailQuota.user_id.in_(
                        user_ids
                    )

                )

            ).all()

        )

    # ---------------------------
    # Batch consumption retrieval
    # ---------------------------

    @staticmethod
    def list_usage(
        user_ids: list[uuid.UUID],
        day: date,
        month: date,
    ) -> list[EmailQuotaUsage]:

        if not user_ids:

            return []

        statement = (

            select(EmailQuotaUsage)

            .where(

                EmailQuotaUsage.user_id.in_(
                    user_ids
                ),

                or_(

                    and_(

                        EmailQuotaUsage.period == "day",

                        EmailQuotaUsage.period_start == day,

                    ),

                    and_(

                        EmailQuotaUsage.period == "month",

                        EmailQuotaUsage.period_start == month,

                    ),

                ),

            )

        )

        return list(

            db.session.scalars(
                statement
            ).all()

        )