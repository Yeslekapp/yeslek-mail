from __future__ import annotations

import importlib
import unittest
import uuid

from datetime import datetime, timedelta, timezone

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pyotp

from flask import Flask

from jinja2 import (
    Environment,
    FileSystemLoader,
)

from services.admin_service import (
    AdminService,
)

from services.admin_mfa_service import (
    AdminMFAService,
)

from services.admin_translation_service import (
    AdminTranslationService,
)


# ---------------------------
# Administrator permission tests
# ---------------------------

class AdminPermissionTests(unittest.TestCase):

    @staticmethod
    def make_user(
        role: str,
        active: bool = True,
    ):

        return SimpleNamespace(

            id=uuid.uuid4(),

            role=role,

            is_active=active,

            is_email_verified=True,

            is_admin=role in (
                "admin",
                "super_admin",
            ),

            is_super_admin=(
                role == "super_admin"
            ),

        )

    def test_customer_cannot_manage_user(self):

        actor = self.make_user("user")

        target = self.make_user("user")

        self.assertFalse(

            AdminService.can_manage(
                actor,
                target,
            )

        )

    def test_admin_can_manage_customer(self):

        actor = self.make_user("admin")

        target = self.make_user("user")

        self.assertTrue(

            AdminService.can_manage(
                actor,
                target,
            )

        )

    def test_admin_cannot_manage_admin(self):

        actor = self.make_user("admin")

        target = self.make_user("admin")

        self.assertFalse(

            AdminService.can_manage(
                actor,
                target,
            )

        )

    def test_super_admin_can_manage_admin(self):

        actor = self.make_user("super_admin")

        target = self.make_user("admin")

        self.assertTrue(

            AdminService.can_manage(
                actor,
                target,
            )

        )

    def test_super_admin_is_protected(self):

        actor = self.make_user("super_admin")

        target = self.make_user("super_admin")

        self.assertFalse(

            AdminService.can_manage(
                actor,
                target,
            )

        )

    def test_admin_cannot_manage_self(self):

        actor = self.make_user("admin")

        self.assertFalse(

            AdminService.can_manage(
                actor,
                actor,
            )

        )

    def test_inactive_admin_is_blocked(self):

        actor = self.make_user(
            "admin",
            active=False,
        )

        target = self.make_user("user")

        self.assertFalse(

            AdminService.can_manage(
                actor,
                target,
            )

        )


# ---------------------------
# TOTP security tests
# ---------------------------

class AdminMFATests(unittest.TestCase):

    def setUp(self):

        self.now = datetime(

            2026,
            1,
            1,
            12,
            0,

            tzinfo=timezone.utc,

        )

        # Random test-only credential.

        self.secret = pyotp.random_base32()

        self.totp = pyotp.TOTP(
            self.secret
        )

    def make_session(
        self,
        *,
        verified_minutes_ago: int = 5,
        idle_minutes: int = 1,
    ):

        return SimpleNamespace(

            revoked_at=None,

            expires_at=(
                self.now
                + timedelta(days=1)
            ),

            admin_mfa_verified_at=(
                self.now
                - timedelta(
                    minutes=verified_minutes_ago
                )
            ),

            admin_last_activity_at=(
                self.now
                - timedelta(
                    minutes=idle_minutes
                )
            ),

        )

    def test_valid_totp(self):

        counter = self.totp.timecode(
            self.now
        )

        code = self.totp.generate_otp(
            counter
        )

        matched = AdminMFAService.match_counter(

            self.secret,

            code,

            self.now,

            None,

        )

        self.assertEqual(
            matched,
            counter,
        )

    def test_replayed_totp(self):

        counter = self.totp.timecode(
            self.now
        )

        code = self.totp.generate_otp(
            counter
        )

        matched = AdminMFAService.match_counter(

            self.secret,

            code,

            self.now,

            counter + 1,

        )

        self.assertIsNone(
            matched
        )

    def test_invalid_totp_format(self):

        self.assertIsNone(

            AdminMFAService.match_counter(

                self.secret,

                "abc123",

                self.now,

                None,

            )

        )

    def test_valid_mfa_session(self):

        self.assertTrue(

            AdminMFAService.session_valid(

                self.make_session(),

                self.now,

            )

        )

    def test_idle_mfa_session(self):

        self.assertFalse(

            AdminMFAService.session_valid(

                self.make_session(

                    verified_minutes_ago=20,

                    idle_minutes=15,

                ),

                self.now,

            )

        )

    def test_expired_mfa_session(self):

        self.assertFalse(

            AdminMFAService.session_valid(

                self.make_session(

                    verified_minutes_ago=480,

                    idle_minutes=1,

                ),

                self.now,

            )

        )

    def test_revoked_session(self):

        item = self.make_session()

        item.revoked_at = self.now

        self.assertFalse(

            AdminMFAService.session_valid(

                item,

                self.now,

            )

        )


# ---------------------------
# Administrator route guard tests
# ---------------------------

class AdminGuardTests(unittest.TestCase):

    def setUp(self):

        self.guard = importlib.import_module(
            "decorators.admin_required"
        )

        self.app = Flask(__name__)

        self.app.config.update(

            TESTING=True,

            PREVIEW_ONLY=False,

        )

        @self.app.get("/admin/mfa", endpoint="admin.mfa")
        def mfa():

            return "MFA"

        @self.app.get("/login", endpoint="auth.login")
        def login():

            return "LOGIN"

        @self.app.route(
            "/protected",
            methods=["GET", "POST"],
        )
        @self.guard.admin_required
        def protected():

            return "OK"

        self.client = self.app.test_client()

    def request_as(
        self,
        role: str,
        *,
        method: str = "GET",
        mfa_valid: bool = False,
    ):

        identifier = uuid.uuid4()

        actor = SimpleNamespace(

            id=identifier,

            is_active=True,

            is_email_verified=True,

            is_admin=role in (
                "admin",
                "super_admin",
            ),

            admin_totp_secret="test-only",

        )

        current_user = SimpleNamespace(

            is_authenticated=True,

            get_id=lambda: str(identifier),

        )

        item = SimpleNamespace()

        with (

            patch.object(
                self.guard,
                "current_user",
                current_user,
            ),

            patch.object(
                self.guard,
                "db",
            ),

            patch.object(
                self.guard,
                "AdminRepository",
            ) as repository,

            patch.object(
                self.guard.SessionService,
                "current_hash",
                return_value="test-digest",
            ),

            patch.object(
                self.guard.AdminMFAService,
                "session_valid",
                return_value=mfa_valid,
            ),

            patch.object(
                self.guard.AdminMFAService,
                "cipher",
            ),

        ):

            repository.get_user.return_value = actor

            repository.lock_session.return_value = item

            return self.client.open(

                "/protected",

                method=method,

            )

    def test_customer_denied(self):

        response = self.request_as(
            "user"
        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_admin_requires_mfa(self):

        response = self.request_as(
            "admin"
        )

        self.assertEqual(
            response.status_code,
            302,
        )

        self.assertTrue(

            response.location.endswith(
                "/admin/mfa"
            )

        )

    def test_admin_post_without_mfa_denied(self):

        response = self.request_as(

            "admin",

            method="POST",

        )

        self.assertEqual(
            response.status_code,
            403,
        )

    def test_verified_admin_allowed(self):

        response = self.request_as(

            "admin",

            mfa_valid=True,

        )

        self.assertEqual(
            response.status_code,
            200,
        )


# ---------------------------
# Translation and template tests
# ---------------------------

class AdminInterfaceTests(unittest.TestCase):

    ROOT = Path(
        __file__
    ).resolve().parents[1]

    def test_translation_keys_match(self):

        french = AdminTranslationService.load(

            str(self.ROOT),

            "fr",

        )

        english = AdminTranslationService.load(

            str(self.ROOT),

            "en",

        )

        def keys(data, prefix=""):

            result = set()

            for key, value in data.items():

                name = f"{prefix}{key}"

                if isinstance(
                    value,
                    dict,
                ):

                    result.update(

                        keys(
                            value,
                            name + ".",
                        )

                    )

                else:

                    result.add(name)

                    self.assertIsInstance(
                        value,
                        str,
                    )

                    self.assertTrue(
                        value.strip()
                    )

            return result

        self.assertEqual(

            keys(french),

            keys(english),

        )

    def test_admin_template_syntax(self):

        environment = Environment(

            loader=FileSystemLoader(

                self.ROOT / "templates"

            ),

            autoescape=True,

        )

        templates = (

            "layouts/admin.html",

            "components/admin/navbar.html",

            "components/admin/sidebar.html",

            "components/admin/stat_card.html",

            "components/admin/alerts.html",

            "admin/dashboard.html",

            "admin/users.html",

            "admin/user_detail.html",

            "admin/mfa.html",

        )

        for template in templates:

            with self.subTest(
                template=template
            ):

                environment.get_template(
                    template
                )


if __name__ == "__main__":

    unittest.main()