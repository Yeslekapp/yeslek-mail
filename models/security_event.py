from __future__ import annotations

import uuid

from extensions import db
from models.user import utc_now


# ---------------------------
# Security audit event
# ---------------------------

class SecurityEvent(db.Model):

    __tablename__ = "security_events"

    id = db.Column(
        db.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = db.Column(
        db.UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    action = db.Column(
        db.String(64),
        nullable=False,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )