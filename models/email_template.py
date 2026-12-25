from __future__ import annotations

import uuid

from sqlalchemy.dialects.postgresql import UUID, JSONB

from extensions import db


# ---------------------------
# Email template model
# ---------------------------

class EmailTemplate(db.Model):

    __tablename__ = "email_templates"

    __table_args__ = (
        db.UniqueConstraint(
            "user_id",
            "name",
            name="uq_email_templates_user_name",
        ),
        db.CheckConstraint(
            "body_format IN ('text', 'html')",
            name="ck_email_templates_format",
        ),
        db.Index(
            "ix_email_templates_user_created",
            "user_id",
            "created_at",
        ),
    )

    # ---------------------------
    # Identity
    # ---------------------------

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
    )

    # ---------------------------
    # Template information
    # ---------------------------

    name = db.Column(
        db.String(120),
        nullable=False,
    )

    description = db.Column(
        db.String(500),
        nullable=True,
    )

    subject = db.Column(
        db.String(255),
        nullable=False,
    )

    body_format = db.Column(
        db.String(10),
        nullable=False,
        default="html",
        server_default="html",
    )

    body = db.Column(
        db.Text,
        nullable=False,
    )

    variables = db.Column(
        JSONB,
        nullable=False,
        default=list,
        server_default=db.text("'[]'::jsonb"),
    )

    is_active = db.Column(
        db.Boolean,
        nullable=False,
        default=True,
        server_default=db.true(),
    )

    # ---------------------------
    # Timestamps
    # ---------------------------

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