from __future__ import annotations

import uuid

from sqlalchemy.dialects.postgresql import UUID

from extensions import db


# ---------------------------
# Contact model
# ---------------------------

class Contact(db.Model):

    __tablename__ = "contacts"

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "email",
            name="uq_contacts_user_email",
        ),
        db.UniqueConstraint(
            "user_id",
            "id",
            name="uq_contacts_user_id",
        ),
        db.CheckConstraint(
            "consent_status IN ('unknown', 'subscribed', 'unsubscribed')",
            name="ck_contacts_consent_status",
        ),
        db.Index(
            "ix_contacts_user_created",
            "user_id",
            "created_at",
        ),
    )

    id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )

    email = db.Column(db.String(254), nullable=False)

    first_name = db.Column(db.String(100), nullable=True)

    last_name = db.Column(db.String(100), nullable=True)

    phone = db.Column(db.String(32), nullable=True)

    consent_status = db.Column(
        db.String(20),
        nullable=False,
        default="unknown",
        server_default="unknown",
    )

    consent_source = db.Column(
        db.String(255),
        nullable=True,
    )

    consent_updated_at = db.Column(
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
        onupdate=db.func.now(),
    )

    @property
    def full_name(self) -> str:

        return " ".join(
            value
            for value in (self.first_name, self.last_name)
            if value
        ) or self.email

    @property
    def is_subscribed(self) -> bool:

        return self.consent_status == "subscribed"