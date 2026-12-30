from __future__ import annotations

import json
import unittest

from pathlib import Path

from urllib.parse import (
    urlsplit,
    parse_qs,
)

from jinja2 import (
    Environment,
    FileSystemLoader,
    StrictUndefined,
    select_autoescape,
)

from services.quota_service import (
    QuotaService,
    QuotaError,
)

from services.dashboard_service import (
    DashboardSnapshot,
)

from services.dashboard_offer_service import (
    DashboardOfferService,
)


# ---------------------------
# Test quota defaults
# ---------------------------

class DashboardQuotaTests(unittest.TestCase):

    def test_default_daily_quota(self) -> None:

        self.assertEqual(

            QuotaService.DEFAULT_DAILY_LIMIT,

            500,

        )

    def test_default_monthly_quota(self) -> None:

        self.assertEqual(

            QuotaService.DEFAULT_MONTHLY_LIMIT,

            10000,

        )

    def test_quota_remaining(self) -> None:

        quota = QuotaService.build_snapshot(

            daily_limit=500,

            monthly_limit=10000,

            daily_used=85,

            monthly_used=850,

        )

        self.assertEqual(
            quota["daily_remaining"],
            415,
        )

        self.assertEqual(
            quota["monthly_remaining"],
            9150,
        )

    def test_updated_quota(self) -> None:

        quota = QuotaService.build_snapshot(

            daily_limit=1000,

            monthly_limit=50000,

            daily_used=85,

            monthly_used=850,

        )

        self.assertEqual(
            quota["daily_remaining"],
            915,
        )

        self.assertEqual(
            quota["monthly_remaining"],
            49150,
        )

    def test_zero_quota(self) -> None:

        quota = QuotaService.build_snapshot(

            daily_limit=0,

            monthly_limit=0,

            daily_used=0,

            monthly_used=0,

        )

        self.assertEqual(
            quota["daily_remaining"],
            0,
        )

        self.assertEqual(
            quota["monthly_remaining"],
            0,
        )

    def test_quota_remaining_never_negative(
        self,
    ) -> None:

        quota = QuotaService.build_snapshot(

            daily_limit=100,

            monthly_limit=1000,

            daily_used=150,

            monthly_used=1500,

        )

        self.assertEqual(
            quota["daily_remaining"],
            0,
        )

        self.assertEqual(
            quota["monthly_remaining"],
            0,
        )

    def test_allowance_exact_limit(self) -> None:

        QuotaService.check_allowance(

            daily_limit=500,

            monthly_limit=10000,

            daily_used=499,

            monthly_used=9999,

            amount=1,

        )

    def test_daily_quota_exceeded(self) -> None:

        with self.assertRaisesRegex(

            QuotaError,

            "^quota_daily_exceeded$",

        ):

            QuotaService.check_allowance(

                daily_limit=500,

                monthly_limit=10000,

                daily_used=500,

                monthly_used=500,

                amount=1,

            )

    def test_monthly_quota_exceeded(self) -> None:

        with self.assertRaisesRegex(

            QuotaError,

            "^quota_monthly_exceeded$",

        ):

            QuotaService.check_allowance(

                daily_limit=500,

                monthly_limit=10000,

                daily_used=10,

                monthly_used=10000,

                amount=1,

            )


# ---------------------------
# Commercial offer tests
# ---------------------------

class DashboardOfferTests(unittest.TestCase):

    def test_phone_normalization(self) -> None:

        self.assertEqual(

            DashboardOfferService.normalize_phone(
                "+33 6 00 00 00 00"
            ),

            "33600000000",

        )

    def test_invalid_phone(self) -> None:

        self.assertIsNone(

            DashboardOfferService.normalize_phone(
                "invalid-phone"
            )

        )

    def test_missing_phone(self) -> None:

        self.assertIsNone(

            DashboardOfferService.normalize_phone(
                None
            )

        )

    def test_whatsapp_message_encoding(self) -> None:

        message = (
            "Bonjour, offre Starter à 17 €."
        )

        url = DashboardOfferService.contact_url(

            "33600000000",

            message,

        )

        if url is None:

            self.fail(
                "WhatsApp URL was not generated"
            )

        parsed = urlsplit(url)

        self.assertEqual(
            parsed.scheme,
            "https",
        )

        self.assertEqual(
            parsed.netloc,
            "wa.me",
        )

        self.assertEqual(
            parsed.path,
            "/33600000000",
        )

        self.assertEqual(

            parse_qs(parsed.query)["text"],

            [message],

        )

    def test_offer_prices(self) -> None:

        offers = DashboardOfferService.get_offers(

            phone=None,

            messages={

                "starter": "Starter test",

                "business": "Business test",

            },

        )

        self.assertEqual(
            len(offers),
            3,
        )

        self.assertEqual(
            offers[0].price_eur,
            0,
        )

        self.assertEqual(
            offers[1].price_eur,
            17,
        )

        self.assertEqual(
            offers[2].price_eur,
            35,
        )

        self.assertEqual(
            offers[0].monthly_limit,
            10000,
        )

        self.assertEqual(
            offers[1].monthly_limit,
            50000,
        )

        self.assertEqual(
            offers[2].monthly_limit,
            100000,
        )

    def test_no_contact_link_without_phone(
        self,
    ) -> None:

        offers = DashboardOfferService.get_offers(

            phone=None,

            messages={

                "starter": "Starter test",

                "business": "Business test",

            },

        )

        for offer in offers:

            self.assertIsNone(
                offer.contact_url
            )


# ---------------------------
# Interface and translations
# ---------------------------

class DashboardTemplateTests(unittest.TestCase):

    ROOT = Path(
        __file__
    ).resolve().parents[1]

    @classmethod
    def translations(
        cls,
        locale: str,
    ) -> dict:

        path = (

            cls.ROOT

            / "l10n"

            / f"{locale}.json"

        )

        with path.open(
            encoding="utf-8"
        ) as file:

            return json.load(
                file
            )["dashboard"]

    @classmethod
    def template_environment(
        cls,
    ) -> Environment:

        return Environment(

            loader=FileSystemLoader(
                cls.ROOT / "templates"
            ),

            autoescape=select_autoescape(
                ["html", "xml"]
            ),

            undefined=StrictUndefined,

        )

    def test_quota_template_rendering(self) -> None:

        environment = (
            self.template_environment()
        )

        template = environment.get_template(
            "components/dashboard_quotas.html"
        )

        snapshot = DashboardSnapshot(

            quota=QuotaService.build_snapshot(

                daily_limit=500,

                monthly_limit=10000,

                daily_used=85,

                monthly_used=850,

            ),

        )

        for locale in ("fr", "en"):

            with self.subTest(locale=locale):

                content = template.render(

                    dashboard_text=self.translations(
                        locale
                    ),

                    snapshot=snapshot,

                    format_number=lambda value: (
                        str(value)
                    ),

                )

                self.assertIn(
                    "10000",
                    content,
                )

                self.assertIn(
                    "9150",
                    content,
                )

                self.assertIn(
                    "<progress",
                    content,
                )

    def test_offer_template_rendering(self) -> None:

        environment = (
            self.template_environment()
        )

        template = environment.get_template(
            "components/dashboard_offers.html"
        )

        for locale in ("fr", "en"):

            with self.subTest(locale=locale):

                translations = self.translations(
                    locale
                )

                offers = (
                    DashboardOfferService.get_offers(

                        phone="33600000000",

                        messages=translations[
                            "offers"
                        ]["messages"],

                    )
                )

                content = template.render(

                    dashboard_text=translations,

                    offers=offers,

                    enterprise_url=(
                        DashboardOfferService.contact_url(

                            "33600000000",

                            translations[
                                "offers"
                            ]["messages"]["enterprise"],

                        )
                    ),

                    format_number=lambda value: (
                        str(value)
                    ),

                )

                self.assertIn(
                    "50000",
                    content,
                )

                self.assertIn(
                    "100000",
                    content,
                )

                self.assertIn(
                    "https://wa.me/",
                    content,
                )

    def test_translation_keys_match(self) -> None:

        french = self.translations("fr")

        english = self.translations("en")

        for key in ("quotas", "offers"):

            self.assertEqual(

                set(french[key]),

                set(english[key]),

            )

        self.assertEqual(

            set(french["offers"]["messages"]),

            set(english["offers"]["messages"]),

        )

        self.assertEqual(

            set(french["offers"]["plans"]),

            set(english["offers"]["plans"]),

        )


# ---------------------------
# Run tests
# ---------------------------

if __name__ == "__main__":

    unittest.main()