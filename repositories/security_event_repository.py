from __future__ import annotations

import uuid

from sqlalchemy import select

from extensions import db
from models.security_event import SecurityEvent


# ---------------------------
# Security event repository
# ---------------------------

class SecurityEventRepository:

    @staticmethod
    def create(
        user_id: uuid.UUID,
        action: str,
    ) -> SecurityEvent:

        event = SecurityEvent(
            user_id=user_id,
            action=action,
        )

        db.session.add(event)

        return event

    @staticmethod
    def list_by_user(
        user_id: uuid.UUID,
        limit: int = 50,
    ) -> list[SecurityEvent]:

        return list(
            db.session.scalars(
                select(SecurityEvent)
                .where(SecurityEvent.user_id == user_id)
                .order_by(SecurityEvent.created_at.desc())
                .limit(max(1, min(limit, 100)))
            ).all()
        )