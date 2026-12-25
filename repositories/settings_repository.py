from __future__ import annotations

import uuid

from sqlalchemy import select

from extensions import db
from models.user import User
from models.user_settings import UserSettings


# ---------------------------
# Settings repository
# ---------------------------

class SettingsRepository:

    @staticmethod
    def lock_user(user_id: uuid.UUID) -> User:

        user = db.session.execute(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        ).scalar_one_or_none()

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):
            raise PermissionError("permission_denied")

        return user

    @staticmethod
    def get(user_id: uuid.UUID) -> UserSettings | None:

        return db.session.get(UserSettings, user_id)

    @classmethod
    def get_or_create(
        cls,
        user_id: uuid.UUID,
    ) -> UserSettings:

        settings = cls.get(user_id)

        if settings is None:

            settings = UserSettings(
                user_id=user_id,
                timezone="UTC",
                activity_notifications=False,
                marketing_notifications=False,
            )

            db.session.add(settings)
            db.session.flush()

        return settings