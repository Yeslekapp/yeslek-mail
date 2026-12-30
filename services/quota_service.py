from __future__ import annotations

import uuid

from datetime import datetime, timezone

from repositories.quota_repository import (
    QuotaRepository,
)

from models.user import utc_now


# ---------------------------
# Quota error
# ---------------------------

class QuotaError(Exception):

    pass


# ---------------------------
# Email quota service
# ---------------------------

class QuotaService:

    DEFAULT_DAILY_LIMIT = 500

    DEFAULT_MONTHLY_LIMIT = 10_000

    MAX_DAILY_LIMIT = 1_000_000

    MAX_MONTHLY_LIMIT = 30_000_000

    # ---------------------------
    # UTC period boundaries
    # ---------------------------

    @staticmethod
    def periods(
        now: datetime | None = None,
    ):

        now = now or utc_now()

        if now.tzinfo is None:

            raise ValueError(
                "Timezone-aware datetime required"
            )

        today = now.astimezone(
            timezone.utc
        ).date()

        month = today.replace(
            day=1
        )

        return today, month

    # ---------------------------
    # Validate quota limits
    # ---------------------------

    @classmethod
    def validate_limits(
        cls,
        daily_limit: int,
        monthly_limit: int,
    ) -> None:

        if (
            type(daily_limit) is not int
            or type(monthly_limit) is not int
        ):

            raise QuotaError(
                "invalid_quota"
            )

        if not (
            0 <= daily_limit <= cls.MAX_DAILY_LIMIT
        ):

            raise QuotaError(
                "invalid_quota"
            )

        if not (
            0 <= monthly_limit <= cls.MAX_MONTHLY_LIMIT
        ):

            raise QuotaError(
                "invalid_quota"
            )

        if daily_limit > monthly_limit:

            raise QuotaError(
                "invalid_quota"
            )

    # ---------------------------
    # Check available quota
    # ---------------------------

    @classmethod
    def check_allowance(
        cls,
        *,
        daily_limit: int,
        monthly_limit: int,
        daily_used: int,
        monthly_used: int,
        amount: int,
    ) -> None:

        if type(amount) is not int or amount <= 0:

            raise QuotaError(
                "invalid_quota"
            )

        cls.validate_limits(

            daily_limit,

            monthly_limit,

        )

        if daily_used + amount > daily_limit:

            raise QuotaError(
                "quota_daily_exceeded"
            )

        if monthly_used + amount > monthly_limit:

            raise QuotaError(
                "quota_monthly_exceeded"
            )

    # ---------------------------
    # Get individual limits
    # ---------------------------

    @classmethod
    def get_limits(
        cls,
        user_id: uuid.UUID,
    ) -> tuple[int, int]:

        quota = QuotaRepository.get(
            user_id
        )

        if quota is None:

            return (

                cls.DEFAULT_DAILY_LIMIT,

                cls.DEFAULT_MONTHLY_LIMIT,

            )

        return (

            quota.daily_limit,

            quota.monthly_limit,

        )

    # ---------------------------
    # Reserve accepted recipients
    # ---------------------------

    @classmethod
    def reserve_locked(
        cls,
        *,
        user_id: uuid.UUID,
        amount: int,
    ) -> None:

        # This method must be called after acquiring
        # the user's PostgreSQL SELECT FOR UPDATE lock.
        #
        # Do not commit here. Consumption and email
        # creation must belong to the same transaction.

        day, month = cls.periods()

        daily_limit, monthly_limit = (
            cls.get_limits(user_id)
        )

        daily = QuotaRepository.get_usage(

            user_id,

            "day",

            day,

        )

        monthly = QuotaRepository.get_usage(

            user_id,

            "month",

            month,

        )

        cls.check_allowance(

            daily_limit=daily_limit,

            monthly_limit=monthly_limit,

            daily_used=daily.used if daily else 0,

            monthly_used=monthly.used if monthly else 0,

            amount=amount,

        )

        QuotaRepository.increment(

            user_id,

            "day",

            day,

            amount,

        )

        QuotaRepository.increment(

            user_id,

            "month",

            month,

            amount,

        )

    # ---------------------------
    # Build consumption snapshot
    # ---------------------------

    @classmethod
    def build_snapshot(
        cls,
        *,
        daily_limit: int,
        monthly_limit: int,
        daily_used: int,
        monthly_used: int,
    ) -> dict[str, int]:

        return {

            "daily_limit": daily_limit,

            "monthly_limit": monthly_limit,

            "daily_used": daily_used,

            "monthly_used": monthly_used,

            "daily_remaining": max(
                0,
                daily_limit - daily_used,
            ),

            "monthly_remaining": max(
                0,
                monthly_limit - monthly_used,
            ),

        }

    # ---------------------------
    # Batch quota snapshots
    # ---------------------------

    @classmethod
    def snapshots(
        cls,
        user_ids: list[uuid.UUID],
    ) -> dict:

        day, month = cls.periods()

        quotas = {

            quota.user_id: quota

            for quota in QuotaRepository.list_limits(
                user_ids
            )

        }

        usage = {

            (
                item.user_id,
                item.period,
            ): int(item.used)

            for item in QuotaRepository.list_usage(

                user_ids,

                day,

                month,

            )

        }

        result = {}

        for user_id in user_ids:

            quota = quotas.get(
                user_id
            )

            result[user_id] = cls.build_snapshot(

                daily_limit=(

                    quota.daily_limit

                    if quota

                    else cls.DEFAULT_DAILY_LIMIT

                ),

                monthly_limit=(

                    quota.monthly_limit

                    if quota

                    else cls.DEFAULT_MONTHLY_LIMIT

                ),

                daily_used=usage.get(
                    (user_id, "day"),
                    0,
                ),

                monthly_used=usage.get(
                    (user_id, "month"),
                    0,
                ),

            )

        return result

    # ---------------------------
    # Individual quota snapshot
    # ---------------------------

    @classmethod
    def get_snapshot(
        cls,
        user_id: uuid.UUID,
    ) -> dict[str, int]:

        return cls.snapshots(
            [user_id]
        )[user_id]

    # ---------------------------
    # Change user quota
    # ---------------------------

    @classmethod
    def update_limits_locked(
        cls,
        *,
        user_id: uuid.UUID,
        daily_limit: int,
        monthly_limit: int,
    ) -> None:

        cls.validate_limits(

            daily_limit,

            monthly_limit,

        )

        QuotaRepository.set_limits(

            user_id,

            daily_limit,

            monthly_limit,

        )