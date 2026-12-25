from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid

from datetime import timedelta

from flask import current_app

from extensions import db

from models.user import utc_now

from models.account_deletion_request import (
    AccountDeletionRequest,
)

from repositories.settings_repository import (
    SettingsRepository,
)

from repositories.account_deletion_repository import (
    AccountDeletionRepository,
)

from services.settings_service import (
    SettingsError,
    settings_transaction,
)

from services.security_event_service import (
    SecurityEventService,
)

from services.email_service import (
    EmailService,
    EmailDeliveryError,
)


# ---------------------------
# Account deletion service
# ---------------------------

class AccountDeletionService:

    EXPIRATION_SECONDS = 300

    REQUEST_COOLDOWN_SECONDS = 900

    MAX_ATTEMPTS = 5

    @staticmethod
    def hash_code(
        user_id: uuid.UUID,
        request_id: uuid.UUID,
        code: str,
    ) -> str:

        pepper = current_app.config["OTP_PEPPER"]

        value = f"account-deletion:{user_id}:{request_id}:{code}"

        return hmac.new(
            pepper.encode("utf-8"),
            value.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    @classmethod
    def request_deletion(cls, user_id: uuid.UUID) -> None:

        code = str(
            secrets.randbelow(1_000_000)
        ).zfill(6)

        request_id = uuid.uuid4()

        with settings_transaction():

            user = SettingsRepository.lock_user(user_id)

            item = AccountDeletionRepository.get(
                user_id,
                for_update=True,
            )

            now = utc_now()

            if item is not None:

                if item.status == "confirmed":

                    raise SettingsError("already_confirmed")

                if now < item.created_at + timedelta(
                    seconds=cls.REQUEST_COOLDOWN_SECONDS
                ):

                    raise SettingsError("request_cooldown")

                db.session.delete(item)
                db.session.flush()

            item = AccountDeletionRequest(
                id=request_id,
                user_id=user_id,
                code_hash=cls.hash_code(
                    user_id,
                    request_id,
                    code,
                ),
                attempts=0,
                status="pending",
                created_at=now,
                expires_at=now + timedelta(
                    seconds=cls.EXPIRATION_SECONDS
                ),
            )

            db.session.add(item)

            recipient = user.email
            locale = user.locale

            SecurityEventService.record(
                user_id,
                "deletion_requested",
            )

        try:

            EmailService.send_deletion_otp(
                recipient=recipient,
                code=code,
                challenge_id=request_id,
                locale=locale,
            )

        except EmailDeliveryError as error:

            with settings_transaction():

                SettingsRepository.lock_user(user_id)

                item = AccountDeletionRepository.get(
                    user_id,
                    for_update=True,
                )

                if (
                    item is not None
                    and item.id == request_id
                    and item.status == "pending"
                ):

                    item.status = "cancelled"
                    item.code_hash = None

            raise SettingsError(
                "email_failed"
            ) from error

    @classmethod
    def confirm(
        cls,
        user_id: uuid.UUID,
        code: str,
    ) -> bool:

        if (
            not isinstance(code, str)
            or len(code) != 6
            or not code.isascii()
            or not code.isdigit()
        ):

            return False

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            item = AccountDeletionRepository.get(
                user_id,
                for_update=True,
            )

            if item is None:

                return False

            if item.status == "confirmed":

                return True

            if item.status != "pending":

                return False

            if (
                item.expires_at <= utc_now()
                or item.attempts >= cls.MAX_ATTEMPTS
            ):

                item.status = "expired"
                item.code_hash = None

                return False

            expected = cls.hash_code(
                user_id,
                item.id,
                code,
            )

            if not hmac.compare_digest(
                item.code_hash or "",
                expected,
            ):

                item.attempts += 1

                if item.attempts >= cls.MAX_ATTEMPTS:

                    item.status = "expired"
                    item.code_hash = None

                return False

            item.status = "confirmed"

            item.confirmed_at = utc_now()

            item.code_hash = None

            SecurityEventService.record(
                user_id,
                "deletion_confirmed",
            )

            return True

    @staticmethod
    def cancel(user_id: uuid.UUID) -> None:

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            item = AccountDeletionRepository.get(
                user_id,
                for_update=True,
            )

            if item is not None and item.status in (
                "pending",
                "confirmed",
            ):

                item.status = "cancelled"

                item.code_hash = None

                SecurityEventService.record(
                    user_id,
                    "deletion_cancelled",
                )