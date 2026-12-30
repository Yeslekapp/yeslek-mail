from __future__ import annotations

import hmac
import re

from datetime import datetime, timedelta

import pyotp

from cryptography.fernet import (
    Fernet,
    InvalidToken,
)

from flask import current_app

from models.user import User, utc_now
from models.user_session import UserSession

from services.admin_audit_service import (
    AdminAuditService,
)


# ---------------------------
# Administrator MFA error
# ---------------------------

class AdminMFAError(Exception):

    pass


# ---------------------------
# Administrator MFA service
# ---------------------------

class AdminMFAService:

    IDLE_TIMEOUT = timedelta(
        minutes=15
    )

    MAX_LIFETIME = timedelta(
        hours=8
    )

    ATTEMPT_WINDOW = timedelta(
        minutes=5
    )

    MAX_ATTEMPTS = 5

    # ---------------------------
    # Encryption
    # ---------------------------

    @staticmethod
    def cipher() -> Fernet:

        key = current_app.config.get(
            "ADMIN_TOTP_KEY"
        )

        if not isinstance(
            key,
            str,
        ) or not key:

            raise AdminMFAError(
                "mfa_unavailable"
            )

        try:

            return Fernet(
                key.encode("ascii")
            )

        except (
            ValueError,
            TypeError,
            UnicodeError,
        ):

            raise AdminMFAError(
                "mfa_unavailable"
            ) from None

    # ---------------------------
    # Generate encrypted credential
    # ---------------------------

    @classmethod
    def generate_secret(cls) -> tuple[str, str]:

        secret = pyotp.random_base32()

        encrypted = cls.cipher().encrypt(
            secret.encode("ascii")
        ).decode("ascii")

        return secret, encrypted

    @classmethod
    def decrypt_secret(
        cls,
        encrypted: str,
    ) -> str:

        try:

            return cls.cipher().decrypt(

                encrypted.encode("ascii")

            ).decode("ascii")

        except (
            InvalidToken,
            UnicodeError,
            ValueError,
        ):

            raise AdminMFAError(
                "mfa_unavailable"
            ) from None

    # ---------------------------
    # Validate MFA session
    # ---------------------------

    @classmethod
    def session_valid(
        cls,
        item: UserSession,
        now: datetime | None = None,
    ) -> bool:

        now = now or utc_now()

        verified_at = item.admin_mfa_verified_at

        last_activity = item.admin_last_activity_at

        if (
            item.revoked_at is not None
            or item.expires_at <= now
            or verified_at is None
            or last_activity is None
        ):

            return False

        return (

            verified_at <= last_activity <= now

            and now - verified_at < cls.MAX_LIFETIME

            and now - last_activity < cls.IDLE_TIMEOUT

        )

    # ---------------------------
    # Match TOTP counter
    # ---------------------------

    @staticmethod
    def match_counter(
        secret: str,
        code: str,
        now: datetime,
        last_counter: int | None,
    ) -> int | None:

        if not isinstance(
            code,
            str,
        ) or not re.fullmatch(
            r"[0-9]{6}",
            code,
        ):

            return None

        totp = pyotp.TOTP(secret)

        counter = totp.timecode(now)

        for candidate in (
            counter,
            counter - 1,
            counter + 1,
        ):

            if candidate < 0:

                continue

            if (
                last_counter is not None
                and candidate <= last_counter
            ):

                continue

            expected = totp.generate_otp(
                candidate
            )

            if hmac.compare_digest(
                expected,
                code,
            ):

                return candidate

        return None

    # ---------------------------
    # Verify administrator TOTP
    # ---------------------------

    @classmethod
    def verify(
        cls,
        user: User,
        item: UserSession,
        code: str,
    ) -> None:

        # The caller must lock both the user
        # and the authenticated session.

        now = utc_now()

        if not user.admin_totp_secret:

            raise AdminMFAError(
                "mfa_not_configured"
            )

        window = user.admin_mfa_window_at

        if (
            window is None
            or now - window >= cls.ATTEMPT_WINDOW
        ):

            user.admin_mfa_window_at = now

            user.admin_mfa_failures = 0

        if user.admin_mfa_failures >= cls.MAX_ATTEMPTS:

            raise AdminMFAError(
                "mfa_rate_limited"
            )

        secret = cls.decrypt_secret(
            user.admin_totp_secret
        )

        counter = cls.match_counter(

            secret,

            code,

            now,

            user.admin_totp_last_counter,

        )

        if counter is None:

            user.admin_mfa_failures += 1

            AdminAuditService.record(

                actor_id=user.id,

                target_id=user.id,

                action="mfa_failed",

            )

            raise AdminMFAError(
                "mfa_invalid"
            )

        user.admin_totp_last_counter = (
            counter
        )

        user.admin_mfa_failures = 0

        user.admin_mfa_window_at = None

        item.admin_mfa_verified_at = now

        item.admin_last_activity_at = now

        AdminAuditService.record(

            actor_id=user.id,

            target_id=user.id,

            action="mfa_verified",

        )