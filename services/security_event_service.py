from __future__ import annotations

import uuid

from repositories.security_event_repository import (
    SecurityEventRepository,
)


# ---------------------------
# Security event service
# ---------------------------

class SecurityEventService:

    ACTIONS = {
        "login",
        "logout",
        "profile_updated",
        "preferences_updated",
        "notifications_updated",
        "session_revoked",
        "sessions_revoked",
        "privacy_export",
        "deletion_requested",
        "deletion_confirmed",
        "deletion_cancelled",
    }

    @classmethod
    def record(
        cls,
        user_id: uuid.UUID,
        action: str,
    ) -> None:

        if action not in cls.ACTIONS:

            raise ValueError("invalid_security_event")

        SecurityEventRepository.create(
            user_id,
            action,
        )