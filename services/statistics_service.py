from __future__ import annotations

import uuid

from dataclasses import dataclass

from datetime import (
    date,
    datetime,
    time,
    timedelta,
    timezone,
)

from repositories.statistics_repository import (
    StatisticsRepository,
)


# ---------------------------
# Statistics error
# ---------------------------

class StatisticsError(Exception):
    pass


# ---------------------------
# Statistics period
# ---------------------------

@dataclass(frozen=True, slots=True)
class StatisticsPeriod:

    name: str
    start: datetime
    end: datetime
    interval: str

    def to_dict(self) -> dict:

        return {
            "name": self.name,
            "start": self.start.date().isoformat(),
            "end": (
                self.end.date() - timedelta(days=1)
            ).isoformat(),
            "interval": self.interval,
            "timezone": "UTC",
        }


# ---------------------------
# Statistics service
# ---------------------------

class StatisticsService:

    PERIODS = {
        "today",
        "7days",
        "30days",
        "90days",
        "year",
        "custom",
    }

    STATUSES = StatisticsRepository.STATUSES

    MAX_PERIOD_DAYS = 366

    # ---------------------------
    # Resolve period
    # ---------------------------

    @classmethod
    def resolve_period(
        cls,
        period: str = "30days",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> StatisticsPeriod:

        today = datetime.now(timezone.utc).date()

        if period not in cls.PERIODS:

            raise StatisticsError("invalid_period")

        end = today

        if period == "today":

            start = today

        elif period == "7days":

            start = today - timedelta(days=6)

        elif period == "30days":

            start = today - timedelta(days=29)

        elif period == "90days":

            start = today - timedelta(days=89)

        elif period == "year":

            start = date(today.year, 1, 1)

        else:

            try:

                start = date.fromisoformat(
                    start_date or ""
                )

                end = date.fromisoformat(
                    end_date or ""
                )

            except (ValueError, TypeError) as error:

                raise StatisticsError(
                    "invalid_dates"
                ) from error

        if start > end or end > today:

            raise StatisticsError("invalid_dates")

        days = (end - start).days + 1

        if days > cls.MAX_PERIOD_DAYS:

            raise StatisticsError("period_too_large")

        interval = "day" if days <= 90 else "month"

        return StatisticsPeriod(
            name=period,
            start=datetime.combine(
                start,
                time.min,
                tzinfo=timezone.utc,
            ),
            end=datetime.combine(
                end + timedelta(days=1),
                time.min,
                tzinfo=timezone.utc,
            ),
            interval=interval,
        )

    # ---------------------------
    # Empty counters
    # ---------------------------

    @classmethod
    def empty_counts(cls) -> dict[str, int]:

        return {
            status: 0
            for status in cls.STATUSES
        }

    # ---------------------------
    # Calculate metrics
    # ---------------------------

    @classmethod
    def calculate_metrics(
        cls,
        counts: dict[str, int],
    ) -> dict:

        values = cls.empty_counts()

        for status in cls.STATUSES:

            values[status] = int(
                counts.get(status, 0)
            )

        total = sum(values.values())

        accepted = (
            values["sent"]
            + values["delivered"]
            + values["bounced"]
        )

        delivered = values["delivered"]

        failed = values["failed"]

        bounced = values["bounced"]

        pending = (
            values["queued"]
            + values["sending"]
        )

        delivery_rate = (
            round(delivered / accepted * 100, 2)
            if accepted
            else None
        )

        return {
            "total": total,
            "sent": accepted,
            "delivered": delivered,
            "failed": failed,
            "bounced": bounced,
            "pending": pending,
            "uncertain": values["uncertain"],
            "delivery_rate": delivery_rate,
            "statuses": values,
        }

    # ---------------------------
    # Group activity
    # ---------------------------

    @classmethod
    def build_activity(
        cls,
        period: StatisticsPeriod,
        rows: list[dict],
    ) -> list[dict]:

        grouped = {}

        for row in rows:

            key = row["date"]

            if key not in grouped:

                grouped[key] = cls.empty_counts()

            status = row["status"]

            if status in cls.STATUSES:

                grouped[key][status] += row["count"]

        current = period.start.date()

        if period.interval == "month":

            current = current.replace(day=1)

        result = []

        while current < period.end.date():

            key = current.isoformat()

            counts = grouped.get(
                key,
                cls.empty_counts(),
            )

            result.append({
                "date": key,
                **cls.calculate_metrics(counts),
            })

            if period.interval == "month":

                if current.month == 12:

                    current = date(
                        current.year + 1,
                        1,
                        1,
                    )

                else:

                    current = date(
                        current.year,
                        current.month + 1,
                        1,
                    )

            else:

                current += timedelta(days=1)

        return result

    # ---------------------------
    # Group breakdown
    # ---------------------------

    @classmethod
    def build_breakdown(
        cls,
        rows: list[dict],
        field: str,
    ) -> list[dict]:

        grouped = {}

        for row in rows:

            name = row[field] or "unknown"

            if name not in grouped:

                grouped[name] = cls.empty_counts()

            status = row["status"]

            if status in cls.STATUSES:

                grouped[name][status] += row["count"]

        result = [
            {
                "name": name,
                **cls.calculate_metrics(counts),
            }
            for name, counts in grouped.items()
        ]

        return sorted(
            result,
            key=lambda item: (
                -item["total"],
                item["name"],
            ),
        )

    # ---------------------------
    # Real statistics
    # ---------------------------

    @classmethod
    def get_statistics(
        cls,
        user_id: uuid.UUID,
        period: StatisticsPeriod,
    ) -> dict:

        args = (
            user_id,
            period.start,
            period.end,
        )

        counts = StatisticsRepository.metrics(*args)

        activity = StatisticsRepository.activity(
            *args,
            interval=period.interval,
        )

        domains = StatisticsRepository.domains(*args)

        sources = StatisticsRepository.sources(*args)

        return {
            "period": period.to_dict(),
            "metrics": cls.calculate_metrics(counts),
            "activity": cls.build_activity(
                period,
                activity,
            ),
            "domains": cls.build_breakdown(
                domains,
                "domain",
            ),
            "sources": cls.build_breakdown(
                sources,
                "source",
            ),
        }

    # ---------------------------
    # Preview statistics
    # ---------------------------

    @classmethod
    def get_preview(
        cls,
        period: StatisticsPeriod,
    ) -> dict:

        activity_rows = []
        domain_rows = []
        source_rows = []

        totals = cls.empty_counts()

        current = period.start.date()

        while current < period.end.date():

            index = current.toordinal()

            daily = {
                "queued": index % 4,
                "sending": index % 2,
                "sent": 5 + index % 9,
                "delivered": 30 + index % 80,
                "failed": index % 5,
                "bounced": index % 3,
                "uncertain": index % 2,
            }

            bucket = (
                current.replace(day=1)
                if period.interval == "month"
                else current
            )

            for status, count in daily.items():

                totals[status] += count

                activity_rows.append({
                    "date": bucket.isoformat(),
                    "status": status,
                    "count": count,
                })

            current += timedelta(days=1)

        for status, count in totals.items():

            first = count * 70 // 100

            domain_rows.extend([
                {
                    "domain": "example.com",
                    "status": status,
                    "count": first,
                },
                {
                    "domain": "example.org",
                    "status": status,
                    "count": count - first,
                },
            ])

            web = count * 40 // 100

            source_rows.extend([
                {
                    "source": "web",
                    "status": status,
                    "count": web,
                },
                {
                    "source": "api",
                    "status": status,
                    "count": count - web,
                },
            ])

        return {
            "period": period.to_dict(),
            "metrics": cls.calculate_metrics(totals),
            "activity": cls.build_activity(
                period,
                activity_rows,
            ),
            "domains": cls.build_breakdown(
                domain_rows,
                "domain",
            ),
            "sources": cls.build_breakdown(
                source_rows,
                "source",
            ),
        }