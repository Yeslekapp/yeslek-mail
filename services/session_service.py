from __future__ import annotations

import hashlib
import secrets
import uuid

from flask import current_app, session

from extensions import db

from models.user import utc_now
from models.user_session import UserSession

from repositories.session_repository import (
    SessionRepository,
)

from repositories.settings_repository import (
    SettingsRepository,
)

from services.settings_service import (
    settings_transaction,
)

from services.security_event_service import (
    SecurityEventService,
)


# ---------------------------
# Session service
# ---------------------------

class SessionService:

    SESSION_KEY = "yeslek_session_token"

    @staticmethod
    def hash_token(token: str) -> str:

        return hashlib.sha256(
            token.encode("utf-8")
        ).hexdigest()

    @classmethod
    def current_hash(cls) -> str | None:

        token = session.get(cls.SESSION_KEY)

        if not isinstance(token, str) or len(token) != 43:

            return None

        return cls.hash_token(token)

    @classmethod
    def create(cls, user_id: uuid.UUID) -> None:

        token = secrets.token_urlsafe(32)

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            item = UserSession(
                user_id=user_id,
                token_hash=cls.hash_token(token),
                expires_at=(
                    utc_now()
                    + current_app.permanent_session_lifetime
                ),
            )

            db.session.add(item)

            SecurityEventService.record(
                user_id,
                "login",
            )

        session[cls.SESSION_KEY] = token

    @classmethod
    def validate(cls, user_id: uuid.UUID) -> bool:

        digest = cls.current_hash()

        if digest is None:

            return False

        return (
            SessionRepository.get_by_hash(
                user_id,
                digest,
            )
            is not None
        )

    @classmethod
    def revoke(
        cls,
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> None:

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            SessionRepository.revoke(
                user_id,
                session_id,
            )

            SecurityEventService.record(
                user_id,
                "session_revoked",
            )

    @classmethod
    def revoke_others(cls, user_id: uuid.UUID) -> None:

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            SessionRepository.revoke_all(
                user_id,
                except_hash=cls.current_hash(),
            )

            SecurityEventService.record(
                user_id,
                "sessions_revoked",
            )

    @classmethod
    def revoke_current(cls, user_id: uuid.UUID) -> None:

        digest = cls.current_hash()

        if digest is None:

            return

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            item = SessionRepository.get_by_hash(
                user_id,
                digest,
            )

            if item is not None:

                SessionRepository.revoke(
                    user_id,
                    item.id,
                )

                SecurityEventService.record(
                    user_id,
                    "logout",
                )

        session.pop(cls.SESSION_KEY, None)