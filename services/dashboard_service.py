from dataclasses import dataclass
from typing import Optional, Sequence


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

        return (self.delivered / self.sent) * 100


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

@dataclass(frozen=True)
class DashboardSnapshot:

    stats: Optional[DashboardStats] = None

    activity: tuple[DashboardActivity, ...] = ()

    recent_emails: tuple[DashboardEmail, ...] = ()


# ---------------------------
# Dashboard service
# ---------------------------

class DashboardService:

    @staticmethod
    def get_snapshot(
        user_id: str | int,
    ) -> DashboardSnapshot:

        if not user_id:
            raise ValueError("User ID is required")

        # PostgreSQL repository integration.

        return DashboardSnapshot()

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