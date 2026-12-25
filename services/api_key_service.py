from __future__ import annotations

import hashlib
import secrets
import re
import uuid

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from flask import current_app

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db

from models.user import User
from models.api_key import APIKey

from repositories.api_key_repository import APIKeyRepository


# ---------------------------
# API key exceptions
# ---------------------------

class APIKeyError(Exception):

    pass


# ---------------------------
# Created API key
# ---------------------------

@dataclass(frozen=True, slots=True)
class CreatedAPIKey:

    api_key: APIKey

    secret: str = field(repr=False)


# ---------------------------
# API authentication identity
# ---------------------------

@dataclass(frozen=True, slots=True)
class APIIdentity:

    key_id: uuid.UUID

    user_id: uuid.UUID

    scope: str


# ---------------------------
# API key service
# ---------------------------

class APIKeyService:

    MAX_ACTIVE_KEYS = 10

    ALLOWED_SCOPES = frozenset({

        "emails:send",

        "emails:read",

        "emails:all",

    })

    ALLOWED_EXPIRATIONS = frozenset({

        30,

        90,

        180,

        365,

    })

    KEY_PATTERN = re.compile(
        r"yl_(?:live|test)_[A-Za-z0-9_-]{43}"
    )

    # ---------------------------
    # Hash API key
    # ---------------------------

    @staticmethod
    def hash_key(secret: str) -> str:

        return hashlib.sha256(

            secret.encode("utf-8")

        ).hexdigest()

    # ---------------------------
    # Generate API key
    # ---------------------------

    @staticmethod
    def generate_key() -> str:

        environment = current_app.config.get(
            "APP_ENV"
        )

        prefix = (

            "yl_live_"

            if environment == "production"

            else "yl_test_"

        )

        return prefix + secrets.token_urlsafe(32)

    # ---------------------------
    # List user API keys
    # ---------------------------

    @staticmethod
    def list_keys(
        user_id: uuid.UUID,
    ) -> list[APIKey]:

        return APIKeyRepository.list_by_user(
            user_id
        )

    # ---------------------------
    # Create API key
    # ---------------------------

    @classmethod
    def create_key(
        cls,
        *,
        user_id: uuid.UUID,
        name: str,
        scope: str,
        expiration_days: int,
    ) -> CreatedAPIKey:

        if current_app.config.get("PREVIEW_ONLY"):

            raise APIKeyError("permission_denied")

        name = (name or "").strip()

        if (

            not name

            or len(name) > 100

            or any(ord(char) < 32 for char in name)

        ):

            raise APIKeyError("invalid_name")

        if scope not in cls.ALLOWED_SCOPES:

            raise APIKeyError("invalid_scope")

        if expiration_days not in cls.ALLOWED_EXPIRATIONS:

            raise APIKeyError("invalid_expiration")

        try:

            user = db.session.scalar(

                select(User)

                .where(User.id == user_id)

                .with_for_update()

            )

            if (

                user is None

                or not user.is_active

                or not user.is_email_verified

            ):

                raise APIKeyError("permission_denied")

            if (

                APIKeyRepository.count_active(user_id)

                >= cls.MAX_ACTIVE_KEYS

            ):

                raise APIKeyError("key_limit")

            secret = cls.generate_key()

            key_hash = cls.hash_key(secret)

            expires_at = (

                datetime.now(timezone.utc)

                + timedelta(days=expiration_days)

            )

            api_key = APIKeyRepository.create(

                user_id=user_id,

                name=name,

                key_prefix=secret[:16],

                key_hash=key_hash,

                scope=scope,

                expires_at=expires_at,

            )

            db.session.commit()

            return CreatedAPIKey(

                api_key=api_key,

                secret=secret,

            )

        except APIKeyError:

            db.session.rollback()

            raise

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.error(
                "API key creation failed"
            )

            raise APIKeyError(
                "operation_failed"
            ) from None

    # ---------------------------
    # Revoke API key
    # ---------------------------

    @staticmethod
    def revoke_key(
        *,
        key_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> None:

        if current_app.config.get("PREVIEW_ONLY"):

            raise APIKeyError("permission_denied")

        try:

            api_key = APIKeyRepository.get_by_id(

                key_id,

                user_id,

                for_update=True,

            )

            if api_key is None:

                raise APIKeyError("key_not_found")

            APIKeyRepository.revoke(api_key)

            db.session.commit()

        except APIKeyError:

            db.session.rollback()

            raise

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.error(
                "API key revocation failed"
            )

            raise APIKeyError(
                "operation_failed"
            ) from None

    # ---------------------------
    # Authenticate API key
    # ---------------------------

    @classmethod
    def authenticate(
        cls,
        secret: str,
        required_scope: str,
    ) -> APIIdentity:

        if current_app.config.get("PREVIEW_ONLY"):

            raise APIKeyError("permission_denied")

        if not cls.KEY_PATTERN.fullmatch(secret):

            raise APIKeyError("invalid_key")

        expected_prefix = (

            "yl_live_"

            if current_app.config.get("APP_ENV") == "production"

            else "yl_test_"

        )

        if not secret.startswith(expected_prefix):

            raise APIKeyError("invalid_key")

        try:

            api_key = APIKeyRepository.get_by_hash(

                cls.hash_key(secret)

            )

            if api_key is None or not api_key.is_active:

                raise APIKeyError("invalid_key")

            user = db.session.get(

                User,

                api_key.user_id,

            )

            if (

                user is None

                or not user.is_active

                or not user.is_email_verified

            ):

                raise APIKeyError("invalid_key")

            if not api_key.has_scope(required_scope):

                raise APIKeyError("permission_denied")

            identity = APIIdentity(

                key_id=api_key.id,

                user_id=api_key.user_id,

                scope=api_key.scope,

            )

            now = datetime.now(timezone.utc)

            # Avoid writing to PostgreSQL on every request.

            if (

                api_key.last_used_at is None

                or api_key.last_used_at <= now - timedelta(minutes=5)

            ):

                api_key.last_used_at = now

            db.session.commit()

            return identity

        except APIKeyError:

            db.session.rollback()

            raise

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.error(
                "API key authentication failed"
            )

            raise APIKeyError(
                "operation_failed"
            ) from None