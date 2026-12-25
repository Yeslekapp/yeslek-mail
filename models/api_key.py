from __future__ import annotations

import uuid

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import UUID

from extensions import db


# ---------------------------
# API key model
# ---------------------------

class APIKey(db.Model):

    __tablename__ = "api_keys"

    __table_args__ = (

        db.UniqueConstraint(
            "key_hash",
            name="uq_api_keys_key_hash",
        ),

        db.CheckConstraint(
            "scope IN ('emails:send', 'emails:read', 'emails:all')",
            name="ck_api_keys_scope",
        ),

    )

    id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    name = db.Column(
        db.String(100),
        nullable=False,
    )

    key_prefix = db.Column(
        db.String(24),
        nullable=False,
    )

    key_hash = db.Column(
        db.String(64),
        nullable=False,
    )

    scope = db.Column(
        db.String(32),
        nullable=False,
        default="emails:send",
    )

    last_used_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    revoked_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
    )

    # ---------------------------
    # Key status
    # ---------------------------

    @property
    def is_revoked(self) -> bool:

        return self.revoked_at is not None

    @property
    def is_expired(self) -> bool:

        return (

            self.expires_at is not None

            and self.expires_at <= datetime.now(timezone.utc)

        )

    @property
    def is_active(self) -> bool:

        return not self.is_revoked and not self.is_expired

    # ---------------------------
    # Masked key
    # ---------------------------

    @property
    def masked_key(self) -> str:

        return f"{self.key_prefix}••••••••••••"

    # ---------------------------
    # Permission validation
    # ---------------------------

    def has_scope(self, scope: str) -> bool:

        if scope not in (
            "emails:send",
            "emails:read",
        ):

            return False

        return self.is_active and (

            self.scope == scope

            or self.scope == "emails:all"

        )