from __future__ import annotations

import uuid

from dataclasses import dataclass
from datetime import date
from typing import Optional, Sequence

from repositories.email_repository import (
    EmailRepository,
)

from repositories.statistics_repository import (
    StatisticsRepository,
)

from services.statistics_service import (
    StatisticsService,
)


from services.quota_service import (
    QuotaService,
)
# ---------------------------
# Dashboard statistics
# ---------------------------

@dataclass(frozen=True)
class DashboardStats:

    sent: int = 0
    delivered: int = 0
    failed: int = 0

    @property
    def delivery_rate(self) -> Optional[float]:

        if self.sent == 0:

            return None

        return round(

            (self.delivered / self.sent) * 100,

            2,

        )


# ---------------------------
# Dashboard activity
# ---------------------------

@dataclass(frozen=True)
class DashboardActivity:

    label: str
    sent: int


# ---------------------------
# Dashboard email
# ---------------------------

@dataclass(frozen=True)
class DashboardEmail:

    recipient: str
    status: str
    subject: str = ""
    sent_at: str = ""


# ---------------------------
# Dashboard snapshot
# ---------------------------

# ---------------------------
# Dashboard snapshot
# ---------------------------

@dataclass(frozen=True)
class DashboardSnapshot:

    stats: Optional[DashboardStats] = None

    activity: tuple[DashboardActivity, ...] = ()

    recent_emails: tuple[DashboardEmail, ...] = ()

    quota: dict[str, int] | None = None


# ---------------------------
# Dashboard service
# ---------------------------

class DashboardService:

    # ---------------------------
    # Real dashboard snapshot
    # ---------------------------

    @staticmethod
    def get_snapshot(
        user_id: str | uuid.UUID,
        weekdays: Sequence[str],
        unavailable_recipient: str,
    ) -> DashboardSnapshot:

        # ---------------------------
        # Validate user ID
        # ---------------------------

        try:

            account_id = uuid.UUID(
                str(user_id)
            )

        except (
            ValueError,
            TypeError,
            AttributeError,
        ) as error:

            raise ValueError(
                "Invalid user ID"
            ) from error

        if len(weekdays) != 7:

            raise ValueError(
                "Invalid weekday translations"
            )

        # ---------------------------
        # Statistics: last 30 days
        # ---------------------------

        stats_period = (
            StatisticsService.resolve_period(
                period="30days",
            )
        )

        counts = StatisticsRepository.metrics(

            account_id,

            stats_period.start,

            stats_period.end,

        )

        metrics = (
            StatisticsService.calculate_metrics(
                counts
            )
        )

        stats = DashboardStats(

            sent=metrics["sent"],

            delivered=metrics["delivered"],

            failed=metrics["failed"],

        )

        # ---------------------------
        # Activity: last 7 days
        # ---------------------------

        activity_period = (
            StatisticsService.resolve_period(
                period="7days",
            )
        )

        activity_rows = (
            StatisticsRepository.activity(

                account_id,

                activity_period.start,

                activity_period.end,

                interval="day",

            )
        )

        activity_data = (
            StatisticsService.build_activity(

                activity_period,

                activity_rows,

            )
        )

        activity = tuple(

            DashboardActivity(

                label=weekdays[
                    date.fromisoformat(
                        item["date"]
                    ).weekday()
                ],

                sent=item["sent"],

            )

            for item in activity_data

        )

        # ---------------------------
        # Recent emails
        # ---------------------------

        messages = EmailRepository.list_by_user(

            user_id=account_id,

            limit=5,

            offset=0,

        )

        recent_emails = tuple(

            DashboardEmail(

                recipient=(

                    ", ".join(
                        message.recipients or []
                    )

                    or unavailable_recipient

                ),

                status=message.status,

                subject=message.subject or "",

                sent_at=(

                    message.sent_at.isoformat()

                    if message.sent_at

                    else ""

                ),

            )

            for message in messages

        )

        # ---------------------------
        # Load real customer quotas
        # ---------------------------

        quota = QuotaService.get_snapshot(
            account_id
        )

        # ---------------------------
        # Dashboard snapshot
        # ---------------------------

        return DashboardSnapshot(

            stats=stats,

            activity=activity,

            recent_emails=recent_emails,

            quota=quota,

        )

    # ---------------------------
    # Development preview
    # ---------------------------

    @staticmethod
    def get_preview(
        weekdays: Sequence[str],
    ) -> DashboardSnapshot:

        amounts = (
            420,
            680,
            530,
            850,
            720,
            910,
            1050,
        )

        activity = tuple(

            DashboardActivity(
                label=label,
                sent=amount,
            )

            for label, amount in zip(
                weekdays,
                amounts,
                strict=True,
            )

        )

        return DashboardSnapshot(

            stats=DashboardStats(
                sent=12580,
                delivered=12315,
                failed=265,
            ),

            activity=activity,
            quota=QuotaService.build_snapshot(

                daily_limit=(
                    QuotaService.DEFAULT_DAILY_LIMIT
                ),

                monthly_limit=(
                    QuotaService.DEFAULT_MONTHLY_LIMIT
                ),

                daily_used=85,

                monthly_used=850,

            ),
            recent_emails=(

                DashboardEmail(
                    recipient="client@example.com",
                    status="delivered",
                ),

                DashboardEmail(
                    recipient="contact@example.com",
                    status="delivered",
                ),

                DashboardEmail(
                    recipient="user@example.com",
                    status="pending",
                ),

                DashboardEmail(
                    recipient="test@example.com",
                    status="failed",
                ),

            ),

        )