from __future__ import annotations

import re

from dataclasses import dataclass

from typing import Mapping

from urllib.parse import urlencode

from services.quota_service import (
    QuotaService,
)


# ---------------------------
# Dashboard offer
# ---------------------------

@dataclass(frozen=True)
class DashboardOffer:

    key: str

    daily_limit: int

    monthly_limit: int

    price_eur: int

    contact_url: str | None = None


# ---------------------------
# Commercial offer service
# ---------------------------

class DashboardOfferService:

    # ---------------------------
    # Normalize WhatsApp number
    # ---------------------------

    @staticmethod
    def normalize_phone(
        value: str | None,
    ) -> str | None:

        if not isinstance(value, str):

            return None

        phone = re.sub(
            r"[\s().-]",
            "",
            value.strip(),
        )

        if phone.startswith("+"):

            phone = phone[1:]

        if not re.fullmatch(
            r"[1-9][0-9]{7,14}",
            phone,
        ):

            return None

        return phone

    # ---------------------------
    # Build WhatsApp contact URL
    # ---------------------------

    @classmethod
    def contact_url(
        cls,
        phone: str | None,
        message: str,
    ) -> str | None:

        normalized = cls.normalize_phone(
            phone
        )

        if normalized is None:

            return None

        query = urlencode({

            "text": message,

        })

        return (
            f"https://wa.me/{normalized}"
            f"?{query}"
        )

    # ---------------------------
    # Get commercial offers
    # ---------------------------

    @classmethod
    def get_offers(
        cls,
        *,
        phone: str | None,
        messages: Mapping[str, str],
    ) -> tuple[DashboardOffer, ...]:

        return (

            DashboardOffer(

                key="free",

                daily_limit=(
                    QuotaService.DEFAULT_DAILY_LIMIT
                ),

                monthly_limit=(
                    QuotaService.DEFAULT_MONTHLY_LIMIT
                ),

                price_eur=0,

            ),

            DashboardOffer(

                key="starter",

                daily_limit=5000,

                monthly_limit=50000,

                price_eur=17,

                contact_url=cls.contact_url(

                    phone,

                    messages["starter"],

                ),

            ),

            DashboardOffer(

                key="business",

                daily_limit=10000,

                monthly_limit=100000,

                price_eur=35,

                contact_url=cls.contact_url(

                    phone,

                    messages["business"],

                ),

            ),

        )