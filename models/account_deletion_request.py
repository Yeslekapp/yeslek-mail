from __future__ import annotations

import uuid

from extensions import db
from models.user import utc_now


# ---------------------------
# Account deletion request
# ---------------------------

class AccountDeletionRequest(db.Model):

    __tablename__ = "account_deletion_requests"

    id = db.Column(
        db.UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = db.Column(
        db.UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )

    code_hash = db.Column(
        db.String(64),
        nullable=True,
    )

    attempts = db.Column(
        db.Integer,
        nullable=False,
        default=0,
    )

    status = db.Column(
        db.String(24),
        nullable=False,
        default="pending",
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
    )

    confirmed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        db.CheckConstraint(
            "status IN ('pending', 'confirmed', 'cancelled', 'expired')",
            name="ck_account_deletion_status",
        ),
        db.CheckConstraint(
            "attempts >= 0",
            name="ck_account_deletion_attempts",
        ),
    )
    