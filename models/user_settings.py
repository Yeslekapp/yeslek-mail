from __future__ import annotations

from extensions import db
from models.user import utc_now


# ---------------------------
# User settings
# ---------------------------

class UserSettings(db.Model):

    __tablename__ = "user_settings"

    user_id = db.Column(
        db.UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True,
    )

    timezone = db.Column(
        db.String(64),
        nullable=False,
        default="UTC",
    )

    activity_notifications = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
    )

    marketing_notifications = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )