from __future__ import annotations

import uuid

from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    String,
    UniqueConstraint,
    text,
)

from sqlalchemy.dialects.postgresql import UUID

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from extensions import db

from models.user import utc_now


# ---------------------------
# Login OTP model
# ---------------------------

class LoginOTP(db.Model):

    __tablename__ = "login_otps"

    # ---------------------------
    # Database constraints
    # ---------------------------

    __table_args__ = (

        UniqueConstraint(
            "user_id",
            name="uq_login_otps_user_id",
        ),

        UniqueConstraint(
            "challenge_id",
            name="uq_login_otps_challenge_id",
        ),

        CheckConstraint(
            "attempts >= 0",
            name="ck_login_otps_attempts",
        ),

        CheckConstraint(
            "expires_at > issued_at",
            name="ck_login_otps_expiration",
        ),

        CheckConstraint(
            "resend_available_at >= issued_at",
            name="ck_login_otps_resend",
        ),

        CheckConstraint(
            "code_hash IS NULL OR char_length(code_hash) = 64",
            name="ck_login_otps_code_hash",
        ),

        Index(
            "ix_login_otps_expires_at",
            "expires_at",
        ),

    )

    # ---------------------------
    # OTP identifier
    # ---------------------------

    id: Mapped[uuid.UUID] = mapped_column(

        UUID(as_uuid=True),

        primary_key=True,

        default=uuid.uuid4,

    )

    # ---------------------------
    # User relationship
    # ---------------------------

    user_id: Mapped[uuid.UUID] = mapped_column(

        UUID(as_uuid=True),

        ForeignKey(
            "users.id",
            ondelete="CASCADE",
        ),

        nullable=False,

    )

    # ---------------------------
    # Challenge identifier
    # ---------------------------

    challenge_id: Mapped[uuid.UUID] = mapped_column(

        UUID(as_uuid=True),

        nullable=False,

        default=uuid.uuid4,

    )

    # ---------------------------
    # HMAC-SHA256 OTP hash
    # ---------------------------

    code_hash: Mapped[str | None] = mapped_column(

        String(64),

        nullable=True,

    )

    # ---------------------------
    # Verification attempts
    # ---------------------------

    attempts: Mapped[int] = mapped_column(

        SmallInteger,

        nullable=False,

        default=0,

        server_default=text("0"),

    )

    attempt_window_started_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

        default=utc_now,

    )

    # ---------------------------
    # OTP issue date
    # ---------------------------

    issued_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

        default=utc_now,

    )

    # ---------------------------
    # OTP expiration
    # ---------------------------

    expires_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

    )

    # ---------------------------
    # Resend availability
    # ---------------------------

    resend_available_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

    )

    # ---------------------------
    # Account OTP lock
    # ---------------------------

    locked_until: Mapped[datetime | None] = mapped_column(

        DateTime(timezone=True),

        nullable=True,

    )

    # ---------------------------
    # OTP consumption
    # ---------------------------

    consumed_at: Mapped[datetime | None] = mapped_column(

        DateTime(timezone=True),

        nullable=True,

    )

    # ---------------------------
    # OTP revocation
    # ---------------------------

    revoked_at: Mapped[datetime | None] = mapped_column(

        DateTime(timezone=True),

        nullable=True,

    )

    # ---------------------------
    # Created date
    # ---------------------------

    created_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

        default=utc_now,

    )

    # ---------------------------
    # Updated date
    # ---------------------------

    updated_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

        default=utc_now,

        onupdate=utc_now,

    )

    # ---------------------------
    # Expiration status
    # ---------------------------

    def is_expired(
        self,
        now: datetime | None = None,
    ) -> bool:

        now = now or utc_now()

        return now >= self.expires_at

    # ---------------------------
    # Consumption status
    # ---------------------------

    @property
    def is_consumed(self) -> bool:

        return self.consumed_at is not None

    # ---------------------------
    # Revocation status
    # ---------------------------

    @property
    def is_revoked(self) -> bool:

        return self.revoked_at is not None

    # ---------------------------
    # Lock status
    # ---------------------------

    def is_locked(
        self,
        now: datetime | None = None,
    ) -> bool:

        now = now or utc_now()

        if self.locked_until is None:

            return False

        return now < self.locked_until

    # ---------------------------
    # Verification availability
    # ---------------------------

    def can_verify(
        self,
        max_attempts: int = 5,
        now: datetime | None = None,
    ) -> bool:

        now = now or utc_now()

        return (

            self.code_hash is not None

            and not self.is_consumed

            and not self.is_revoked

            and not self.is_expired(now)

            and not self.is_locked(now)

            and self.attempts < max_attempts

        )

    # ---------------------------
    # Resend availability
    # ---------------------------

    def can_resend(
        self,
        now: datetime | None = None,
    ) -> bool:

        now = now or utc_now()

        return (

            not self.is_consumed

            and not self.is_revoked

            and not self.is_locked(now)

            and now >= self.resend_available_at

        )