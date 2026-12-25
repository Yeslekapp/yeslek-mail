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

from math import ceil
from types import SimpleNamespace
from typing import Any

from repositories.history_repository import (
    HistoryRepository,
)


# ---------------------------
# History exception
# ---------------------------

class HistoryError(Exception):
    pass


# ---------------------------
# History filters
# ---------------------------

@dataclass(frozen=True, slots=True)
class HistoryFilters:

    search: str = ""

    status: str = ""

    source: str = ""

    date_from: date | None = None

    date_to: date | None = None

    page: int = 1

    per_page: int = 25

    # ---------------------------
    # Query parameters
    # ---------------------------

    def to_query(self) -> dict[str, Any]:

        return {
            "search": self.search,
            "status": self.status,
            "source": self.source,
            "date_from": (
                self.date_from.isoformat()
                if self.date_from
                else ""
            ),
            "date_to": (
                self.date_to.isoformat()
                if self.date_to
                else ""
            ),
            "per_page": self.per_page,
        }


# ---------------------------
# History pagination
# ---------------------------

@dataclass(slots=True)
class HistoryPage:

    messages: list[Any]

    total: int

    page: int

    per_page: int

    @property
    def pages(self) -> int:

        return max(
            1,
            ceil(
                self.total / self.per_page
            ),
        )

    @property
    def has_previous(self) -> bool:

        return self.page > 1

    @property
    def has_next(self) -> bool:

        return self.page < self.pages

    @property
    def previous_page(self) -> int:

        return max(
            1,
            self.page - 1,
        )

    @property
    def next_page(self) -> int:

        return min(
            self.pages,
            self.page + 1,
        )

    @property
    def first_item(self) -> int:

        if not self.messages:

            return 0

        return (
            (self.page - 1)
            * self.per_page
            + 1
        )

    @property
    def last_item(self) -> int:

        if not self.messages:

            return 0

        return (
            self.first_item
            + len(self.messages)
            - 1
        )


# ---------------------------
# History service
# ---------------------------

class HistoryService:

    ALLOWED_STATUSES = frozenset({
        "queued",
        "sending",
        "sent",
        "delivered",
        "failed",
        "bounced",
        "uncertain",
    })

    ALLOWED_SOURCES = frozenset({
        "web",
        "api",
    })

    ALLOWED_PAGE_SIZES = frozenset({
        10,
        25,
        50,
        100,
    })

    # ---------------------------
    # Validate filters
    # ---------------------------

    @classmethod
    def validate_filters(
        cls,
        filters: HistoryFilters,
    ) -> None:

        if len(filters.search) > 254:

            raise HistoryError(
                "invalid_search"
            )

        if (
            filters.status
            and filters.status
            not in cls.ALLOWED_STATUSES
        ):

            raise HistoryError(
                "invalid_status"
            )

        if (
            filters.source
            and filters.source
            not in cls.ALLOWED_SOURCES
        ):

            raise HistoryError(
                "invalid_source"
            )

        if not 1 <= filters.page <= 10000:

            raise HistoryError(
                "invalid_page"
            )

        if (
            filters.per_page
            not in cls.ALLOWED_PAGE_SIZES
        ):

            raise HistoryError(
                "invalid_page"
            )

        if (
            filters.date_from
            and filters.date_to
            and filters.date_from
            > filters.date_to
        ):

            raise HistoryError(
                "invalid_dates"
            )

        if filters.date_to == date.max:

            raise HistoryError(
                "invalid_dates"
            )

    # ---------------------------
    # UTC date boundaries
    # ---------------------------

    @staticmethod
    def _date_boundaries(
        filters: HistoryFilters,
    ) -> tuple[
        datetime | None,
        datetime | None,
    ]:

        start = None

        end = None

        if filters.date_from:

            start = datetime.combine(
                filters.date_from,
                time.min,
                tzinfo=timezone.utc,
            )

        if filters.date_to:

            end = datetime.combine(
                filters.date_to
                + timedelta(days=1),
                time.min,
                tzinfo=timezone.utc,
            )

        return start, end

    # ---------------------------
    # Get email history
    # ---------------------------

    @classmethod
    def get_history(
        cls,
        user_id: uuid.UUID,
        filters: HistoryFilters,
    ) -> HistoryPage:

        cls.validate_filters(
            filters
        )

        start, end = cls._date_boundaries(
            filters
        )

        messages, total = (
            HistoryRepository.list_by_user(
                user_id=user_id,
                page=filters.page,
                per_page=filters.per_page,
                search=filters.search.strip(),
                status=filters.status,
                source=filters.source,
                date_from=start,
                date_to=end,
            )
        )

        return HistoryPage(
            messages=messages,
            total=total,
            page=filters.page,
            per_page=filters.per_page,
        )

    # ---------------------------
    # Get email details
    # ---------------------------

    @staticmethod
    def get_message(
        user_id: uuid.UUID,
        message_id: uuid.UUID,
    ):

        message = HistoryRepository.get_by_id(
            message_id=message_id,
            user_id=user_id,
        )

        if message is None:

            raise HistoryError(
                "message_not_found"
            )

        return message

    # ---------------------------
    # Build statistics
    # ---------------------------

    @staticmethod
    def _build_statistics(
        counts: dict[str, int],
    ) -> dict[str, int]:

        return {
            "total": sum(
                counts.values()
            ),
            "sent": (
                counts.get("sent", 0)
                + counts.get("delivered", 0)
            ),
            "delivered": counts.get(
                "delivered",
                0,
            ),
            "failed": (
                counts.get("failed", 0)
                + counts.get("bounced", 0)
            ),
            "pending": (
                counts.get("queued", 0)
                + counts.get("sending", 0)
            ),
            "uncertain": counts.get(
                "uncertain",
                0,
            ),
        }

    # ---------------------------
    # Real statistics
    # ---------------------------

    @classmethod
    def get_statistics(
        cls,
        user_id: uuid.UUID,
    ) -> dict[str, int]:

        counts = (
            HistoryRepository.count_by_status(
                user_id
            )
        )

        return cls._build_statistics(
            counts
        )

    # ---------------------------
    # Preview messages
    # ---------------------------

    @staticmethod
    def _preview_messages(
        locale: str = "fr",
    ) -> list[Any]:

        now = datetime.now(
            timezone.utc
        )

        subjects = (
            [
                "Confirmation de commande",
                "Votre code de vérification",
                "Bienvenue sur Yeslek",
                "Confirmation de paiement",
                "Votre facture",
                "Notification de sécurité",
                "Réinitialisation du mot de passe",
                "Confirmation de recharge",
            ]
            if locale == "fr"
            else [
                "Order confirmation",
                "Your verification code",
                "Welcome to Yeslek",
                "Payment confirmation",
                "Your invoice",
                "Security notification",
                "Password reset",
                "Top-up confirmation",
            ]
        )

        statuses = [
            "delivered",
            "sent",
            "delivered",
            "failed",
            "queued",
            "sending",
            "bounced",
            "uncertain",
        ]

        messages = []

        for index, subject in enumerate(
            subjects,
            start=1,
        ):

            status = statuses[
                index - 1
            ]

            created_at = (
                now
                - timedelta(
                    minutes=index * 35
                )
            )

            sent_at = (
                created_at
                + timedelta(seconds=2)
                if status in (
                    "sent",
                    "delivered",
                    "bounced",
                )
                else None
            )

            delivered_at = (
                created_at
                + timedelta(seconds=5)
                if status == "delivered"
                else None
            )

            failed_at = (
                created_at
                + timedelta(seconds=5)
                if status in (
                    "failed",
                    "bounced",
                )
                else None
            )

            message = SimpleNamespace(

                id=uuid.UUID(
                    int=index
                ),

                sender_email=(
                    "contact@example.com"
                ),

                sender_name="Yeslek Mail",

                recipients=[
                    f"client{index}@example.com"
                ],

                cc=[],

                bcc=[],

                reply_to=None,

                subject=subject,

                status=status,

                source=(
                    "api"
                    if index % 2 == 0
                    else "web"
                ),

                text_body=(
                    "Ceci est un message de démonstration."
                    if locale == "fr"
                    else "This is a demonstration message."
                ),

                html_body=None,

                attempts=(
                    0
                    if status == "queued"
                    else 1
                ),

                error_code=(
                    "smtp_rejected"
                    if status in (
                        "failed",
                        "bounced",
                    )
                    else None
                ),

                smtp_response_code=(
                    550
                    if status in (
                        "failed",
                        "bounced",
                    )
                    else 250
                    if sent_at
                    else None
                ),

                message_id=(
                    f"<demo-{index}@example.com>"
                ),

                created_at=created_at,

                sent_at=sent_at,

                delivered_at=delivered_at,

                failed_at=failed_at,

                content_deleted_at=None,

                content_expires_at=(
                    created_at
                    + timedelta(days=30)
                ),

                attachments=[],

            )

            messages.append(
                message
            )

        return messages

    # ---------------------------
    # Preview history
    # ---------------------------

    @classmethod
    def get_preview_history(
        cls,
        filters: HistoryFilters,
        locale: str = "fr",
    ) -> HistoryPage:

        cls.validate_filters(
            filters
        )

        messages = cls._preview_messages(
            locale
        )

        start, end = cls._date_boundaries(
            filters
        )

        search = (
            filters.search
            .strip()
            .casefold()
        )

        if search:

            messages = [
                message
                for message in messages
                if search in (
                    message.subject
                    + " "
                    + message.sender_email
                    + " "
                    + " ".join(
                        message.recipients
                    )
                    + " "
                    + str(message.id)
                ).casefold()
            ]

        if filters.status:

            messages = [
                message
                for message in messages
                if message.status
                == filters.status
            ]

        if filters.source:

            messages = [
                message
                for message in messages
                if message.source
                == filters.source
            ]

        if start is not None:

            messages = [
                message
                for message in messages
                if message.created_at >= start
            ]

        if end is not None:

            messages = [
                message
                for message in messages
                if message.created_at < end
            ]

        total = len(
            messages
        )

        offset = (
            (filters.page - 1)
            * filters.per_page
        )

        return HistoryPage(
            messages=messages[
                offset:
                offset + filters.per_page
            ],
            total=total,
            page=filters.page,
            per_page=filters.per_page,
        )

    # ---------------------------
    # Preview statistics
    # ---------------------------

    @classmethod
    def get_preview_statistics(
        cls,
    ) -> dict[str, int]:

        counts: dict[str, int] = {}

        for message in cls._preview_messages():

            counts[message.status] = (
                counts.get(
                    message.status,
                    0,
                )
                + 1
            )

        return cls._build_statistics(
            counts
        )

    # ---------------------------
    # Preview message details
    # ---------------------------

    @classmethod
    def get_preview_message(
        cls,
        message_id: uuid.UUID,
        locale: str = "fr",
    ):

        for message in cls._preview_messages(
            locale
        ):

            if message.id == message_id:

                return message

        raise HistoryError(
            "message_not_found"
        )