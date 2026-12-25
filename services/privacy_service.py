from __future__ import annotations

import json
import uuid

from repositories.settings_repository import (
    SettingsRepository,
)

from repositories.session_repository import (
    SessionRepository,
)

from repositories.security_event_repository import (
    SecurityEventRepository,
)

from services.settings_service import (
    SettingsService,
    settings_transaction,
)

from services.security_event_service import (
    SecurityEventService,
)


# ---------------------------
# Privacy service
# ---------------------------

class PrivacyService:

    @classmethod
    def export_account(
        cls,
        user_id: uuid.UUID,
    ) -> bytes:

        with settings_transaction():

            user = SettingsRepository.lock_user(user_id)

            settings = SettingsService.get(user_id)

            sessions = SessionRepository.list_active(user_id)

            events = SecurityEventRepository.list_by_user(
                user_id,
                limit=100,
            )

            payload = {
                "profile": {
                    "id": str(user.id),
                    "full_name": user.full_name,
                    "email": user.email,
                    "locale": user.locale,
                    "created_at": user.created_at.isoformat(),
                    "email_verified_at": (
                        user.email_verified_at.isoformat()
                        if user.email_verified_at
                        else None
                    ),
                },
                "preferences": {
                    "timezone": settings.timezone,
                    "activity_notifications": (
                        settings.activity_notifications
                    ),
                    "marketing_notifications": (
                        settings.marketing_notifications
                    ),
                },
                "sessions": [
                    {
                        "id": str(item.id),
                        "created_at": item.created_at.isoformat(),
                        "expires_at": item.expires_at.isoformat(),
                    }
                    for item in sessions
                ],
                "security_events": [
                    {
                        "action": item.action,
                        "created_at": item.created_at.isoformat(),
                    }
                    for item in events
                ],
            }

            SecurityEventService.record(
                user_id,
                "privacy_export",
            )

        return json.dumps(
            payload,
            ensure_ascii=False,
            indent=4,
        ).encode("utf-8")