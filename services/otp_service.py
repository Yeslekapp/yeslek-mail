from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid

from dataclasses import dataclass, field

from datetime import datetime, timedelta

from argon2 import PasswordHasher

from argon2.exceptions import HashingError

from email_validator import (
    EmailNotValidError,
    validate_email,
)

from flask import current_app

from redis.exceptions import RedisError

from sqlalchemy import func, select

from sqlalchemy.exc import SQLAlchemyError

from extensions import db, get_redis

from models.user import User, utc_now

from models.otp import LoginOTP

from services.yeslek_mail_service import (
    YeslekMailService,
    YeslekMailDeliveryError,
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
    # Normalize authentication email
    # ---------------------------

    @staticmethod
    def _normalize_email(
        email: str,
    ) -> str | None:

        if not isinstance(email, str):

            return None

        clean_email = email.strip()

        if not clean_email or len(clean_email) > 254:

            return None

        try:

            result = validate_email(

                clean_email,

                check_deliverability=False,

                allow_smtputf8=False,

            )

        except EmailNotValidError:

            return None

        normalized_email = (
            result.normalized.strip()
        )

        if len(normalized_email) > 254:

            return None

        return normalized_email

    # ---------------------------
    # Allowed authentication email
    # ---------------------------

    @classmethod
    def is_allowed_email(
        cls,
        email: str,
    ) -> bool:

        return (
            cls._normalize_email(email)
            is not None
        )

    # ---------------------------
    # Lock authentication email
    # ---------------------------

    @staticmethod
    def _lock_email(
        email: str,
    ) -> None:

        digest = hashlib.sha256(

            (
                "yeslek-mail:signup:"
                + email.casefold()
            ).encode("utf-8")

        ).digest()

        lock_id = int.from_bytes(

            digest[:8],

            byteorder="big",

            signed=True,

        )

        db.session.execute(

            select(

                func.pg_advisory_xact_lock(
                    lock_id
                )

            )

        )

    # ---------------------------
    # Create passwordless account
    # ---------------------------

    @classmethod
    def _create_user(
        cls,
        email: str,
        locale: str,
    ) -> User:

        supported_locales = current_app.config.get(

            "SUPPORTED_LANGUAGES",

            ("fr", "en"),

        )

        default_locale = current_app.config.get(

            "DEFAULT_LANGUAGE",

            "fr",

        )

        if locale not in supported_locales:

            locale = default_locale

        # ---------------------------
        # Generate default account name
        # ---------------------------

        local_part = email.rsplit(
            "@",
            1,
        )[0]

        full_name = " ".join(

            local_part
            .replace(".", " ")
            .replace("_", " ")
            .replace("-", " ")
            .split()

        )[:120]

        if not full_name:

            full_name = local_part[:120]

        # ---------------------------
        # Generate random password hash
        # ---------------------------

        try:

            password_hash = PasswordHasher().hash(

                secrets.token_urlsafe(48)

            )

        except HashingError:

            raise OTPUnavailable(
                "Account creation unavailable"
            ) from None

        # ---------------------------
        # Create unverified account
        # ---------------------------

        user = User()

        user.full_name = full_name

        user.email = email

        user.password_hash = password_hash

        user.locale = locale

        user.is_active = True

        user.email_verified_at = None

        # ---------------------------
        # Save account in transaction
        # ---------------------------

        db.session.add(user)

        db.session.flush()

        return user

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
            or not OTPService.is_allowed_email(
                user.email
            )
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
    # Deliver OTP through Yeslek Mail
    # ---------------------------

    @classmethod
    def _deliver(
        cls,
        issued: _IssuedOTP,
    ) -> None:

        try:

            YeslekMailService.send_login_otp(

                recipient=issued.recipient,

                code=issued.code,

                challenge_id=issued.challenge_id,

                locale=issued.locale,

            )

        except YeslekMailDeliveryError as error:

            # ---------------------------
            # Revoke undelivered code
            # ---------------------------

            cls._revoke(

                issued.challenge_id,

            )

            current_app.logger.warning(

            current_app.logger.warning(

                "Login OTP delivery failed through Yeslek Mail: %s",

                str(error),

            )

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
        locale: str = "fr",
    ) -> uuid.UUID:

        cls._ensure_available()

        dummy_challenge = uuid.uuid4()

        # ---------------------------
        # Validate authentication email
        # ---------------------------

        normalized_email = cls._normalize_email(
            email
        )

        if normalized_email is None:

            return dummy_challenge

        email = normalized_email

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
            # Prevent concurrent registration
            # ---------------------------

            cls._lock_email(
                email
            )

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

            if len(users) > 1:

                db.session.rollback()

                current_app.logger.warning(

                    "Ambiguous authentication account"

                )

                return dummy_challenge

            # ---------------------------
            # Existing account
            # ---------------------------

            if users:

                user = users[0]

                if (
                    not user.is_active
                    or not cls.is_allowed_email(
                        user.email
                    )
                ):

                    db.session.rollback()

                    return dummy_challenge

            # ---------------------------
            # Automatic registration
            # ---------------------------

            else:

                if not current_app.config.get(

                    "AUTH_PUBLIC_SIGNUP_ENABLED",

                    False,

                ):

                    db.session.rollback()

                    return dummy_challenge

                user = cls._create_user(

                    email=email,

                    locale=locale,

                )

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

            # ---------------------------
            # Prepare secure OTP
            # ---------------------------

            issued = cls._prepare_otp(

                user,

                otp,

                utc_now(),

            )

            if issued is None:

                db.session.rollback()

                return dummy_challenge

            # ---------------------------
            # Commit account and OTP
            # ---------------------------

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

                raise OTPUnavailable(
                    "OTP request temporarily unavailable"
                )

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

                raise OTPUnavailable(
                    "OTP resend temporarily unavailable"
                )

            # ---------------------------
            # Email rate limit
            # ---------------------------

            if not cls._allow_email(
                user.email
            ):

                raise OTPUnavailable(
                    "OTP request temporarily unavailable"
                )

            # ---------------------------
            # Generate replacement code
            # ---------------------------

            issued = cls._prepare_otp(

                user,

                otp,

                now,

            )

            if issued is None:

                raise OTPUnavailable(
                    "OTP resend temporarily unavailable"
                )

            # ---------------------------
            # Commit replacement OTP
            # ---------------------------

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

            # ---------------------------
            # Commit successful verification
            # ---------------------------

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