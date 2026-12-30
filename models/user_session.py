from __future__ import annotations

import uuid

from extensions import db
from models.user import utc_now


# ---------------------------
# Authenticated session
# ---------------------------

class UserSession(db.Model):

    __tablename__ = "user_sessions"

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

    token_hash = db.Column(
        db.String(64),
        nullable=False,
        unique=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        index=True,
    )

    revoked_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    # ---------------------------
    # Administrator MFA session
    # ---------------------------

    admin_mfa_verified_at = db.Column(

        db.DateTime(timezone=True),

        nullable=True,

    )

    admin_last_activity_at = db.Column(

        db.DateTime(timezone=True),

        nullable=True,

    )