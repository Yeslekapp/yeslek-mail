from __future__ import annotations

import secrets
import uuid

from datetime import datetime, timezone

from sqlalchemy.dialects.postgresql import UUID

from extensions import db


# ---------------------------
# Domain model
# ---------------------------

class Domain(db.Model):

    __tablename__ = "domains"

    __table_args__ = (

        db.UniqueConstraint(
            "name",
            name="uq_domains_name",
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
        db.String(253),
        nullable=False,
    )

    verification_token = db.Column(
        db.String(128),
        nullable=False,
        default=lambda: secrets.token_urlsafe(32),
    )

    is_verified = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    spf_verified = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    dkim_verified = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    dmarc_verified = db.Column(
        db.Boolean,
        nullable=False,
        default=False,
        server_default=db.false(),
    )

    dkim_selector = db.Column(
        db.String(63),
        nullable=False,
        default="yeslek",
    )

    dkim_public_key = db.Column(
        db.Text,
        nullable=True,
    )

    verified_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    last_checked_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
    )

    updated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    # ---------------------------
    # Verification DNS name
    # ---------------------------

    @property
    def verification_name(self) -> str:

        return f"_yeslek-verification.{self.name}"

    # ---------------------------
    # Verification DNS value
    # ---------------------------

    @property
    def verification_value(self) -> str:

        return (
            f"yeslek-verification="
            f"{self.verification_token}"
        )

    # ---------------------------
    # DKIM DNS name
    # ---------------------------

    @property
    def dkim_name(self) -> str:

        return (
            f"{self.dkim_selector}"
            f"._domainkey.{self.name}"
        )

    # ---------------------------
    # DMARC DNS name
    # ---------------------------

    @property
    def dmarc_name(self) -> str:

        return f"_dmarc.{self.name}"

    # ---------------------------
    # DNS readiness
    # ---------------------------

    @property
    def dns_ready(self) -> bool:

        return bool(

            self.is_verified

            and self.spf_verified

            and self.dkim_verified

            and self.dmarc_verified

        )