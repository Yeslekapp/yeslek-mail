from __future__ import annotations

import hashlib
import hmac

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

from flask import current_app

from redis import Redis
from redis.exceptions import RedisError

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db
from models.user import User


# ---------------------------
# Private login exception
# ---------------------------

class PrivateLoginUnavailable(Exception):

    pass


# ---------------------------
# Private login service
# ---------------------------

class PrivateLoginService:

    _hasher = PasswordHasher()

    # ---------------------------
    # Check private login
    # ---------------------------

    @staticmethod
    def is_enabled() -> bool:

        return bool(
            current_app.config.get(
                "PRIVATE_LOGIN_ENABLED",
                False,
            )
        )

    # ---------------------------
    # Match administrator email
    # ---------------------------

    @classmethod
    def matches_email(cls, email: str) -> bool:

        if not cls.is_enabled():

            return False

        configured_email = str(
            current_app.config.get(
                "PRIVATE_LOGIN_EMAIL",
                "",
            )
        ).strip().lower()

        normalized_email = (
            email or ""
        ).strip().lower()

        if not configured_email:

            return False

        return hmac.compare_digest(
            configured_email.encode("utf-8"),
            normalized_email.encode("utf-8"),
        )

    # ---------------------------
    # Redis attempt key
    # ---------------------------

    @staticmethod
    def _attempt_key(email: str) -> str:

        digest = hashlib.sha256(
            email.strip().lower().encode("utf-8")
        ).hexdigest()

        return f"yeslek-mail:private-login:{digest}"

    # ---------------------------
    # Reserve login attempt
    # ---------------------------

    @classmethod
    def _reserve_attempt(
        cls,
        client: Redis,
        key: str,
    ) -> bool:

        max_attempts = int(
            current_app.config.get(
                "PRIVATE_LOGIN_MAX_ATTEMPTS",
                5,
            )
        )

        lock_seconds = int(
            current_app.config.get(
                "PRIVATE_LOGIN_LOCK_SECONDS",
                1800,
            )
        )

        script = """
        local count = tonumber(
            redis.call('GET', KEYS[1]) or '0'
        )

        if count >= tonumber(ARGV[1]) then
            return 0
        end

        count = redis.call('INCR', KEYS[1])

        if count == 1 or count == tonumber(ARGV[1]) then
            redis.call('EXPIRE', KEYS[1], ARGV[2])
        end

        return 1
        """

        result = client.eval(
            script,
            1,
            key,
            max_attempts,
            lock_seconds,
        )

        return result == 1

    # ---------------------------
    # Verify private login
    # ---------------------------

    @classmethod
    def verify(
        cls,
        email: str,
        code: str,
    ) -> User | None:

        if not cls.matches_email(email):

            return None

        if (
            not isinstance(code, str)
            or len(code) != 4
            or not code.isascii()
            or not code.isdigit()
        ):

            return None

        config = current_app.config

        code_hash = config.get(
            "PRIVATE_LOGIN_CODE_HASH",
            "",
        )

        redis_url = config.get(
            "REDIS_URL",
            "",
        )

        if (
            not isinstance(code_hash, str)
            or not code_hash.startswith("$argon2id$")
            or not redis_url
        ):

            raise PrivateLoginUnavailable(
                "Private login unavailable"
            )

        client = None

        key = cls._attempt_key(email)

        try:

            client = Redis.from_url(
                redis_url,
                socket_connect_timeout=3,
                socket_timeout=3,
                decode_responses=True,
            )

            # ---------------------------
            # Check attempt limit
            # ---------------------------

            if not cls._reserve_attempt(
                client,
                key,
            ):

                return None

            # ---------------------------
            # Verify Argon2id code
            # ---------------------------

            try:

                valid = cls._hasher.verify(
                    code_hash,
                    code,
                )

            except Argon2Error:

                return None

            if not valid:

                return None

            # ---------------------------
            # Find administrator
            # ---------------------------

            statement = (
                select(User)
                .where(
                    func.lower(User.email)
                    == email.strip().lower()
                )
                .limit(2)
            )

            users = db.session.execute(
                statement
            ).scalars().all()

            if len(users) != 1:

                return None

            user = users[0]

            # ---------------------------
            # Validate account status
            # ---------------------------

            if (
                not user.is_active
                or not user.is_email_verified
            ):

                return None

            # ---------------------------
            # Reset attempt counter
            # ---------------------------

            client.delete(key)

            return user

        except (
            RedisError,
            SQLAlchemyError,
            ValueError,
        ) as error:

            db.session.rollback()

            current_app.logger.warning(
                "Private login failed: %s",
                type(error).__name__,
            )

            raise PrivateLoginUnavailable(
                "Private login unavailable"
            ) from None

        finally:

            if client is not None:

                client.close()