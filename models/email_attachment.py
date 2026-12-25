from __future__ import annotations

import uuid

from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import deferred

from extensions import db


# ---------------------------
# Email attachment model
# ---------------------------

class EmailAttachment(db.Model):

    __tablename__ = "email_attachments"

    # ---------------------------
    # Identity
    # ---------------------------

    id = db.Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    email_message_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey(
            "email_messages.id",
            ondelete="CASCADE",
        ),
        nullable=False,
        index=True,
    )

    # ---------------------------
    # Attachment information
    # ---------------------------

    filename = db.Column(
        db.String(255),
        nullable=False,
    )

    content_type = db.Column(
        db.String(120),
        nullable=False,
    )

    size = db.Column(
        db.Integer,
        nullable=False,
    )

    sha256 = db.Column(
        db.String(64),
        nullable=False,
    )

    # ---------------------------
    # Binary content
    # ---------------------------

    content = deferred(
        db.Column(
            db.LargeBinary,
            nullable=True,
        )
    )

    # ---------------------------
    # Timestamps
    # ---------------------------

    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        server_default=db.func.now(),
    )

    # ---------------------------
    # Relationships
    # ---------------------------

    email_message = db.relationship(
        "EmailMessage",
        back_populates="attachments",
    )