from __future__ import annotations

import uuid
import unittest

from datetime import datetime, timezone

from typing import cast

from models.user import User

from services.quota_service import (
    QuotaService,
    QuotaError,
)

from services.admin_service import (
    AdminService,
)


# ---------------------------
# Quota validation tests
# ---------------------------

class QuotaValidationTests(unittest.TestCase):

    # ---------------------------
    # Default limits
    # ---------------------------

    def test_default_limits(self) -> None:

        QuotaService.validate_limits(
            100,
            3000,
        )

    # ---------------------------
    # Custom limits
    # ---------------------------

    def test_custom_limits(self) -> None:

        QuotaService.validate_limits(
            1000,
            30000,
        )

    # ---------------------------
    # Disabled sending
    # ---------------------------

    def test_zero_limits(self) -> None:

        QuotaService.validate_limits(
            0,
            0,
        )

    # ---------------------------
    # Negative daily limit
    # ---------------------------

    def test_negative_daily_limit(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(
                -1,
                3000,
            )

    # ---------------------------
    # Negative monthly limit
    # ---------------------------

    def test_negative_monthly_limit(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(
                100,
                -1,
            )

    # ---------------------------
    # Invalid limits order
    # ---------------------------

    def test_daily_exceeds_monthly(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(
                5000,
                3000,
            )

    # ---------------------------
    # Daily maximum exceeded
    # ---------------------------

    def test_daily_maximum_exceeded(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(
                1000001,
                30000000,
            )

    # ---------------------------
    # Monthly maximum exceeded
    # ---------------------------

    def test_monthly_maximum_exceeded(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(
                100,
                30000001,
            )

    # ---------------------------
    # Invalid string value
    # ---------------------------

    def test_invalid_string(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(

                cast(int, "100"),

                3000,

            )

    # ---------------------------
    # Invalid boolean value
    # ---------------------------

    def test_invalid_boolean(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(

                True,

                3000,

            )

    # ---------------------------
    # Invalid decimal value
    # ---------------------------

    def test_invalid_decimal(self) -> None:

        with self.assertRaises(QuotaError):

            QuotaService.validate_limits(

                cast(int, 100.5),

                3000,

            )

    # ---------------------------
    # Maximum authorized limits
    # ---------------------------

    def test_maximum_limits(self) -> None:

        QuotaService.validate_limits(

            1000000,

            30000000,

        )


# ---------------------------
# Quota period tests
# ---------------------------

class QuotaPeriodTests(unittest.TestCase):

    # ---------------------------
    # Same calendar day
    # ---------------------------

    def test_same_day_period(self) -> None:

        morning = datetime(

            2026,
            12,
            30,
            8,
            0,

            tzinfo=timezone.utc,

        )

        evening = datetime(

            2026,
            12,
            30,
            23,
            59,

            tzinfo=timezone.utc,

        )

        self.assertEqual(

            QuotaService.periods(
                morning
            ),

            QuotaService.periods(
                evening
            ),

        )

    # ---------------------------
    # Daily quota rollover
    # ---------------------------

    def test_new_day_period(self) -> None:

        first = datetime(

            2026,
            12,
            30,
            23,
            59,

            tzinfo=timezone.utc,

        )

        second = datetime(

            2026,
            12,
            31,
            0,
            0,

            tzinfo=timezone.utc,

        )

        self.assertNotEqual(

            QuotaService.periods(
                first
            ),

            QuotaService.periods(
                second
            ),

        )

    # ---------------------------
    # Monthly quota rollover
    # ---------------------------

    def test_new_month_period(self) -> None:

        first = datetime(

            2026,
            12,
            31,
            23,
            59,

            tzinfo=timezone.utc,

        )

        second = datetime(

            2027,
            1,
            1,
            0,
            0,

            tzinfo=timezone.utc,

        )

        self.assertNotEqual(

            QuotaService.periods(
                first
            ),

            QuotaService.periods(
                second
            ),

        )


# ---------------------------
# Quota permission tests
# ---------------------------

class QuotaPermissionTests(unittest.TestCase):
    # ---------------------------
    # Create test user
    # ---------------------------

    @staticmethod
    def make_user(

        identifier: str,

        role: str,

    ) -> User:

        user = User()

        user.id = uuid.uuid5(

            uuid.NAMESPACE_DNS,

            identifier,

        )

        user.full_name = "Test User"

        user.email = f"{identifier}@example.com"

        user.role = role

        user.locale = "fr"

        user.is_active = True

        user.email_verified_at = datetime.now(
            timezone.utc
        )

        return user

    # ---------------------------
    # Customer permissions
    # ---------------------------

    def test_customer_cannot_manage_quota(
        self,
    ) -> None:

        actor = self.make_user(

            "customer-1",

            "user",

        )

        target = self.make_user(

            "customer-2",

            "user",

        )

        self.assertFalse(

            AdminService.can_manage_quota(

                actor,

                target,

            )

        )

    # ---------------------------
    # Administrator permissions
    # ---------------------------

    def test_admin_cannot_manage_quota(
        self,
    ) -> None:

        actor = self.make_user(

            "admin-1",

            "admin",

        )

        target = self.make_user(

            "customer-1",

            "user",

        )

        self.assertFalse(

            AdminService.can_manage_quota(

                actor,

                target,

            )

        )

    # ---------------------------
    # Super administrator permissions
    # ---------------------------

    def test_super_admin_can_manage_customer(
        self,
    ) -> None:

        actor = self.make_user(

            "super-1",

            "super_admin",

        )

        target = self.make_user(

            "customer-1",

            "user",

        )

        self.assertTrue(

            AdminService.can_manage_quota(

                actor,

                target,

            )

        )


# ---------------------------
# Run tests
# ---------------------------

if __name__ == "__main__":

    unittest.main()