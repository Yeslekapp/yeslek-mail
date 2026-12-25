from __future__ import annotations

import uuid

from datetime import datetime, timezone

from flask_login import UserMixin

from sqlalchemy import (
    Boolean,
    DateTime,
    String,
    Text,
)

from sqlalchemy.dialects.postgresql import UUID

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
)

from extensions import db


# ---------------------------
# UTC datetime
# ---------------------------

def utc_now() -> datetime:

    return datetime.now(
        timezone.utc
    )


# ---------------------------
# User model
# ---------------------------

class User(UserMixin, db.Model):

    __tablename__ = "users"

    # ---------------------------
    # User identifier
    # ---------------------------

    id: Mapped[uuid.UUID] = mapped_column(

        UUID(as_uuid=True),

        primary_key=True,

        default=uuid.uuid4,

    )

    # ---------------------------
    # User profile
    # ---------------------------

    full_name: Mapped[str] = mapped_column(

        String(120),

        nullable=False,

    )

    email: Mapped[str] = mapped_column(

        String(320),

        nullable=False,

        unique=True,

        index=True,

    )

    # ---------------------------
    # Password hash
    # ---------------------------

    password_hash: Mapped[str] = mapped_column(

        Text,

        nullable=False,

    )

    # ---------------------------
    # Preferred language
    # ---------------------------

    locale: Mapped[str] = mapped_column(

        String(10),

        nullable=False,

        default="fr",

    )

    # ---------------------------
    # Account status
    # ---------------------------

    is_active: Mapped[bool] = mapped_column(

        Boolean,

        nullable=False,

        default=True,

    )

    # ---------------------------
    # Email verification
    # ---------------------------

    email_verified_at: Mapped[datetime | None] = (
        mapped_column(

            DateTime(timezone=True),

            nullable=True,

        )
    )

    # ---------------------------
    # Account timestamps
    # ---------------------------

    created_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

        default=utc_now,

    )

    updated_at: Mapped[datetime] = mapped_column(

        DateTime(timezone=True),

        nullable=False,

        default=utc_now,

        onupdate=utc_now,

    )

    # ---------------------------
    # Flask Login identifier
    # ---------------------------

    def get_id(self) -> str:

        return str(
            self.id
        )

    # ---------------------------
    # Email verification status
    # ---------------------------

    @property
    def is_email_verified(self) -> bool:

        return self.email_verified_at is not None

    # ---------------------------
    # Account initial
    # ---------------------------

    @property
    def account_initial(self) -> str:

        name = (
            self.full_name or ""
        ).strip()

        if name:

            return name[0].upper()

        email = (
            self.email or ""
        ).strip()

        if email:

            return email[0].upper()

        return "U"