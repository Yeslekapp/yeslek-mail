from __future__ import annotations

import uuid

from contextlib import contextmanager
from types import SimpleNamespace
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import current_app

from sqlalchemy.exc import SQLAlchemyError

from extensions import db

from repositories.settings_repository import (
    SettingsRepository,
)

from services.security_event_service import (
    SecurityEventService,
)


# ---------------------------
# Settings errors
# ---------------------------

class SettingsError(Exception):
    pass


# ---------------------------
# Settings transaction
# ---------------------------

@contextmanager
def settings_transaction():

    if current_app.config.get("PREVIEW_ONLY"):

        raise SettingsError("permission_denied")

    try:

        yield

        db.session.commit()

    except PermissionError as error:

        db.session.rollback()

        raise SettingsError(
            "permission_denied"
        ) from error

    except SQLAlchemyError as error:

        db.session.rollback()

        raise SettingsError(
            "operation_failed"
        ) from error

    except Exception:

        db.session.rollback()

        raise


# ---------------------------
# Settings service
# ---------------------------

class SettingsService:

    TIMEZONES = (
        "UTC",
        "Europe/Paris",
        "Europe/London",
        "Europe/Berlin",
        "Europe/Istanbul",
        "Asia/Kabul",
        "Asia/Karachi",
        "Asia/Dubai",
        "America/New_York",
    )

    @staticmethod
    def defaults():

        return SimpleNamespace(
            timezone="UTC",
            activity_notifications=False,
            marketing_notifications=False,
        )

    @classmethod
    def get(cls, user_id: uuid.UUID):

        return (
            SettingsRepository.get(user_id)
            or cls.defaults()
        )

    @staticmethod
    def update_profile(
        user_id: uuid.UUID,
        full_name: str,
    ) -> None:

        name = (full_name or "").strip()

        if (
            not name
            or len(name) > 120
            or any(ord(char) < 32 for char in name)
        ):

            raise SettingsError("invalid_name")

        with settings_transaction():

            user = SettingsRepository.lock_user(user_id)

            user.full_name = name

            SecurityEventService.record(
                user_id,
                "profile_updated",
            )

    @classmethod
    def update_preferences(
        cls,
        user_id: uuid.UUID,
        locale: str,
        timezone: str,
    ) -> None:

        if locale not in ("fr", "en"):

            raise SettingsError("invalid_language")

        if timezone not in cls.TIMEZONES:

            raise SettingsError("invalid_timezone")

        try:

            ZoneInfo(timezone)

        except ZoneInfoNotFoundError as error:

            raise SettingsError(
                "invalid_timezone"
            ) from error

        with settings_transaction():

            user = SettingsRepository.lock_user(user_id)

            settings = SettingsRepository.get_or_create(
                user_id
            )

            user.locale = locale

            settings.timezone = timezone

            SecurityEventService.record(
                user_id,
                "preferences_updated",
            )

    @staticmethod
    def update_notifications(
        user_id: uuid.UUID,
        activity: bool,
        marketing: bool,
    ) -> None:

        with settings_transaction():

            SettingsRepository.lock_user(user_id)

            settings = SettingsRepository.get_or_create(
                user_id
            )

            settings.activity_notifications = bool(activity)

            settings.marketing_notifications = bool(marketing)

            SecurityEventService.record(
                user_id,
                "notifications_updated",
            )