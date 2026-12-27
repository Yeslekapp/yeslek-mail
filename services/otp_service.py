from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid

from dataclasses import dataclass, field

from datetime import datetime, timedelta

from flask import current_app

from redis.exceptions import RedisError

from sqlalchemy import func, select

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, get_redis

from models.user import User, utc_now

from models.otp import LoginOTP

from services.brevo_service import (
    BrevoService,
    BrevoDeliveryError,
)


# ---------------------------
# OTP service error
# ---------------------------

class OTPUnavailable(Exception):

    pass


# ---------------------------
# Temporary OTP delivery data
# ---------------------------

@dataclass(frozen=True)
class _IssuedOTP:

    challenge_id: uuid.UUID

    recipient: str

    locale: str

    code: str = field(repr=False)


# ---------------------------
# OTP service
# ---------------------------

class OTPService:

    # ---------------------------
    # Protect real authentication
    # ---------------------------

    @staticmethod
    def _ensure_available() -> None:

        if current_app.config.get(
            "PREVIEW_ONLY",
            False,
        ):

            raise OTPUnavailable(
                "OTP is disabled in preview mode"
            )

    # ---------------------------
    # Allowed authentication email
    # ---------------------------

    @staticmethod
    def is_allowed_email(
        email: str,
    ) -> bool:

        if not isinstance(email, str):

            return False

        allowed_email = current_app.config.get(
            "AUTH_ALLOWED_EMAIL",
            "",
        )

        if not isinstance(allowed_email, str):

            return False

        if not allowed_email:

            return False

        return hmac.compare_digest(

            email.strip().casefold().encode("utf-8"),

            allowed_email.strip().casefold().encode("utf-8"),

        )

    # ---------------------------
    # HMAC signature
    # ---------------------------

    @staticmethod
    def _signature(value: str) -> str:

        pepper = current_app.config.get(
            "OTP_PEPPER"
        )

        if (
            not isinstance(pepper, str)
            or len(pepper) < 32
        ):

            raise OTPUnavailable(
                "OTP service is not configured"
            )

        return hmac.new(

            pepper.encode("utf-8"),

            value.encode("utf-8"),

            hashlib.sha256,

        ).hexdigest()

    # ---------------------------
    # Generate OTP
    # ---------------------------

    @staticmethod
    def _generate_code() -> str:

        length = int(

            current_app.config["OTP_LENGTH"]

        )

        if not 4 <= length <= 8:

            raise OTPUnavailable(
                "Invalid OTP configuration"
            )

        value = secrets.randbelow(

            10 ** length

        )

        return str(value).zfill(
            length
        )

    # ---------------------------
    # Hash OTP
    # ---------------------------

    @classmethod
    def _hash_code(
        cls,
        user_id: uuid.UUID,
        challenge_id: uuid.UUID,
        code: str,
    ) -> str:

        return cls._signature(

            f"login:{user_id}:{challenge_id}:{code}"

        )

    # ---------------------------
    # Redis request limit
    # ---------------------------

    @classmethod
    def _allow_request(
        cls,
        category: str,
        value: str,
        limit: int,
    ) -> bool:

        redis_client = get_redis()

        digest = cls._signature(

            f"rate:{category}:{value}"

        )

        key = (

            f"yeslek-mail:otp:{category}:{digest}"

        )

        script = """
        local count = redis.call('INCR', KEYS[1])

        if count == 1 then
            redis.call('EXPIRE', KEYS[1], ARGV[1])
        end

        return count
        """

        count = redis_client.eval(

            script,

            1,

            key,

            current_app.config[
                "OTP_REQUEST_WINDOW_SECONDS"
            ],

        )

        if not isinstance(count, int):

            raise OTPUnavailable(
                "Invalid Redis rate limit response"
            )

        return count <= int(limit)

    # ---------------------------
    # IP request limit
    # ---------------------------

    @classmethod
    def _allow_ip(
        cls,
        ip_address: str,
    ) -> bool:

        return cls._allow_request(

            "ip",

            ip_address,

            current_app.config[
                "OTP_MAX_REQUESTS_PER_IP"
            ],

        )

    # ---------------------------
    # Email request limit
    # ---------------------------

    @classmethod
    def _allow_email(
        cls,
        email: str,
    ) -> bool:

        return cls._allow_request(

            "email",

            email.strip().casefold(),

            current_app.config[
                "OTP_MAX_REQUESTS_PER_EMAIL"
            ],

        )

    # ---------------------------
    # Lock user and OTP challenge
    # ---------------------------

    @staticmethod
    def _lock_challenge(
        challenge_id: uuid.UUID,
    ) -> tuple[User | None, LoginOTP | None]:

        user_id = db.session.execute(

            select(LoginOTP.user_id).where(

                LoginOTP.challenge_id == challenge_id

            )

        ).scalar_one_or_none()

        if user_id is None:

            return None, None

        # ---------------------------
        # Lock user first
        # ---------------------------

        user = db.session.execute(

            select(User)

            .where(

                User.id == user_id

            )

            .with_for_update()

            .execution_options(
                populate_existing=True
            )

        ).scalar_one_or_none()

        if (
            user is None
            or not user.is_active
            or not OTPService.is_allowed_email(user.email)
        ):

            return None, None

        # ---------------------------
        # Lock OTP second
        # ---------------------------

        otp = db.session.execute(

            select(LoginOTP)

            .where(

                LoginOTP.user_id == user_id,

                LoginOTP.challenge_id == challenge_id,

            )

            .with_for_update()

            .execution_options(
                populate_existing=True
            )

        ).scalar_one_or_none()

        return user, otp

    # ---------------------------
    # Prepare a new OTP
    # ---------------------------

    @classmethod
    def _prepare_otp(
        cls,
        user: User,
        otp: LoginOTP | None,
        now: datetime,
    ) -> _IssuedOTP | None:

        config = current_app.config

        max_attempts = int(

            config["OTP_MAX_ATTEMPTS"]

        )

        if otp is None:

            otp = LoginOTP()

            otp.user_id = user.id

            otp.attempts = 0

            otp.attempt_window_started_at = now

            db.session.add(otp)

        else:

            # ---------------------------
            # Check temporary lock
            # ---------------------------

            if otp.is_locked(now):

                return None

            # ---------------------------
            # Check resend cooldown
            # ---------------------------

            if now < otp.resend_available_at:

                return None

            attempt_window_end = (

                otp.attempt_window_started_at

                + timedelta(

                    seconds=config[
                        "OTP_ATTEMPT_WINDOW_SECONDS"
                    ]

                )

            )

            # ---------------------------
            # Reset expired attempt window
            # ---------------------------

            if (
                otp.is_consumed
                or now >= attempt_window_end
            ):

                otp.attempts = 0

                otp.attempt_window_started_at = now

            if otp.attempts >= max_attempts:

                return None

        # ---------------------------
        # Generate new challenge
        # ---------------------------

        challenge_id = uuid.uuid4()

        code = cls._generate_code()

        otp.challenge_id = challenge_id

        otp.code_hash = cls._hash_code(

            user.id,

            challenge_id,

            code,

        )

        # ---------------------------
        # Expiration
        # ---------------------------

        otp.issued_at = now

        otp.expires_at = (

            now + timedelta(

                seconds=config[
                    "OTP_EXPIRATION_SECONDS"
                ]

            )

        )

        otp.resend_available_at = (

            now + timedelta(

                seconds=config[
                    "OTP_RESEND_SECONDS"
                ]

            )

        )

        # ---------------------------
        # Reset challenge status
        # ---------------------------

        otp.consumed_at = None

        otp.revoked_at = None

        otp.locked_until = None

        # ---------------------------
        # Preserve verification attempts
        # during resend
        # ---------------------------

        return _IssuedOTP(

            challenge_id=challenge_id,

            recipient=user.email,

            locale=user.locale,

            code=code,

        )

    # ---------------------------
    # Revoke failed delivery
    # ---------------------------

    @classmethod
    def _revoke(
        cls,
        challenge_id: uuid.UUID,
    ) -> None:

        try:

            user, otp = cls._lock_challenge(

                challenge_id,

            )

            if (
                user is not None
                and otp is not None
                and not otp.is_consumed
            ):

                otp.code_hash = None

                otp.revoked_at = utc_now()

            db.session.commit()

        except SQLAlchemyError:

            db.session.rollback()

            raise OTPUnavailable(
                "OTP revocation failed"
            ) from None



    # ---------------------------
    # Deliver OTP through Brevo
    # ---------------------------

    @classmethod
    def _deliver(
        cls,
        issued: _IssuedOTP,
    ) -> None:

        try:

            BrevoService.send_login_otp(

                recipient=issued.recipient,

                code=issued.code,

                challenge_id=issued.challenge_id,

                locale=issued.locale,

            )

        except BrevoDeliveryError:

            # ---------------------------
            # Revoke undelivered code
            # ---------------------------

            cls._revoke(

                issued.challenge_id,

            )

            current_app.logger.warning(

                "Login OTP delivery failed",

            )

            # Keep the public response generic
            # to reduce account enumeration.

    # ---------------------------
    # Request login OTP
    # ---------------------------

    @classmethod
    def issue(
        cls,
        email: str,
        ip_address: str,
    ) -> uuid.UUID:

        cls._ensure_available()

        dummy_challenge = uuid.uuid4()

        if not isinstance(email, str):

            return dummy_challenge

        email = email.strip()

        if not email or len(email) > 320:

            return dummy_challenge

        try:

            # ---------------------------
            # Apply Redis rate limits
            # ---------------------------

            if not cls._allow_ip(
                ip_address
            ):

                return dummy_challenge

            if not cls._allow_email(
                email
            ):

                return dummy_challenge

            # ---------------------------
            # Restrict authentication access
            # ---------------------------

            if not cls.is_allowed_email(email):

                return dummy_challenge

            # ---------------------------
            # Find and lock account
            # ---------------------------

            users = db.session.execute(

                select(User)

                .where(

                    func.lower(User.email)
                    == email.lower()

                )

                .order_by(User.id)

                .limit(2)

                .with_for_update()

                .execution_options(
                    populate_existing=True
                )

            ).scalars().all()

            # ---------------------------
            # Prevent ambiguous accounts
            # ---------------------------

            if len(users) != 1:

                db.session.rollback()

                return dummy_challenge

            user = users[0]

            if (
                not user.is_active
                or not cls.is_allowed_email(user.email)
            ):

                db.session.rollback()

                return dummy_challenge

            # ---------------------------
            # Lock existing OTP
            # ---------------------------

            otp = db.session.execute(

                select(LoginOTP)

                .where(

                    LoginOTP.user_id == user.id

                )

                .with_for_update()

                .execution_options(
                    populate_existing=True
                )

            ).scalar_one_or_none()

            issued = cls._prepare_otp(

                user,

                otp,

                utc_now(),

            )

            if issued is None:

                db.session.rollback()

                return dummy_challenge

            db.session.commit()

        except (
            SQLAlchemyError,
            RedisError,
            RuntimeError,
            OTPUnavailable,
        ) as error:

            db.session.rollback()

            current_app.logger.warning(

                "OTP issue failed: %s",

                type(error).__name__,

            )

            raise OTPUnavailable(
                "OTP service unavailable"
            ) from None

        # ---------------------------
        # Deliver after database commit
        # ---------------------------

        cls._deliver(
            issued
        )

        return issued.challenge_id

    # ---------------------------
    # Resend OTP
    # ---------------------------

    @classmethod
    def resend(
        cls,
        challenge_id: uuid.UUID,
        ip_address: str,
    ) -> uuid.UUID:

        cls._ensure_available()

        dummy_challenge = uuid.uuid4()

        if not isinstance(
            challenge_id,
            uuid.UUID,
        ):

            return dummy_challenge

        try:

            # ---------------------------
            # IP rate limit
            # ---------------------------

            if not cls._allow_ip(
                ip_address
            ):

                return dummy_challenge

            # ---------------------------
            # Lock challenge
            # ---------------------------

            user, otp = cls._lock_challenge(

                challenge_id,

            )

            if user is None or otp is None:

                db.session.rollback()

                return dummy_challenge

            now = utc_now()

            # ---------------------------
            # Reject consumed or expired OTP
            # ---------------------------

            if (
                otp.is_consumed
                or otp.is_expired(now)
                or otp.is_locked(now)
            ):

                db.session.rollback()

                return dummy_challenge

            # ---------------------------
            # Enforce resend cooldown
            # ---------------------------

            if now < otp.resend_available_at:

                db.session.rollback()

                return dummy_challenge

            # ---------------------------
            # Email rate limit
            # ---------------------------

            if not cls._allow_email(
                user.email
            ):

                db.session.rollback()

                return dummy_challenge

            # ---------------------------
            # Generate replacement code
            # ---------------------------

            issued = cls._prepare_otp(

                user,

                otp,

                now,

            )

            if issued is None:

                db.session.rollback()

                return dummy_challenge

            db.session.commit()

        except (
            SQLAlchemyError,
            RedisError,
            RuntimeError,
            OTPUnavailable,
        ) as error:

            db.session.rollback()

            current_app.logger.warning(

                "OTP resend failed: %s",

                type(error).__name__,

            )

            raise OTPUnavailable(
                "OTP service unavailable"
            ) from None

        # ---------------------------
        # Deliver replacement code
        # ---------------------------

        cls._deliver(
            issued
        )

        return issued.challenge_id

    # ---------------------------
    # Verify OTP
    # ---------------------------

    @classmethod
    def verify(
        cls,
        challenge_id: uuid.UUID,
        code: str,
    ) -> User | None:

        cls._ensure_available()

        config = current_app.config

        if not isinstance(
            challenge_id,
            uuid.UUID,
        ):

            return None

        # ---------------------------
        # Validate code format
        # ---------------------------

        if (
            not isinstance(code, str)
            or len(code) != config["OTP_LENGTH"]
            or not code.isascii()
            or not code.isdigit()
        ):

            return None

        try:

            # ---------------------------
            # Lock user and challenge
            # ---------------------------

            user, otp = cls._lock_challenge(

                challenge_id,

            )

            if user is None or otp is None:

                db.session.rollback()

                return None

            now = utc_now()

            max_attempts = int(

                config["OTP_MAX_ATTEMPTS"]

            )

            # ---------------------------
            # Validate challenge status
            # ---------------------------

            if not otp.can_verify(

                max_attempts=max_attempts,

                now=now,

            ):

                db.session.rollback()

                return None

            # ---------------------------
            # Compare OTP hash
            # ---------------------------

            expected_hash = cls._hash_code(

                user.id,

                challenge_id,

                code,

            )

            valid = hmac.compare_digest(

                otp.code_hash or "",

                expected_hash,

            )

            # ---------------------------
            # Invalid code
            # ---------------------------

            if not valid:

                otp.attempts += 1

                if otp.attempts >= max_attempts:

                    otp.locked_until = (

                        now + timedelta(

                            seconds=config[
                                "OTP_LOCK_SECONDS"
                            ]

                        )

                    )

                    otp.code_hash = None

                    otp.revoked_at = now

                db.session.commit()

                return None

            # ---------------------------
            # Consume OTP
            # ---------------------------

            otp.consumed_at = now

            otp.code_hash = None

            # ---------------------------
            # Verify user email
            # ---------------------------

            if user.email_verified_at is None:

                user.email_verified_at = now

            db.session.commit()

            return user

        except (
            SQLAlchemyError,
            OTPUnavailable,
        ) as error:

            db.session.rollback()

            current_app.logger.warning(

                "OTP verification failed: %s",

                type(error).__name__,

            )

            raise OTPUnavailable(
                "OTP verification unavailable"
            ) from None