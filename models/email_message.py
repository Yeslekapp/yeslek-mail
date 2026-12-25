from __future__ import annotations

import uuid

from sqlalchemy.dialects.postgresql import UUID, JSONB

from extensions import db


# ---------------------------
# Email message model
# ---------------------------

class EmailMessage(db.Model):

    __tablename__ = "email_messages"

    __table_args__ = (

        db.UniqueConstraint(
            "user_id",
            "idempotency_key",
            name="uq_email_messages_idempotency",
        ),

        db.CheckConstraint(
            "status IN ("
            "'queued', "
            "'sending', "
            "'sent', "
            "'delivered', "
            "'failed', "
            "'bounced', "
            "'uncertain'"
            ")",
            name="ck_email_messages_status",
        ),

        db.CheckConstraint(
            "source IN ('web', 'api')",
            name="ck_email_messages_source",
        ),

        db.CheckConstraint(
            "attempts >= 0",
            name="ck_email_messages_attempts",
        ),

        db.Index(
            "ix_email_messages_user_created",
            "user_id",
            "created_at",
        ),

        db.Index(
            "ix_email_messages_status_created",
            "status",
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
        index=True,
    )

    api_key_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey(
            "api_keys.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    domain_id = db.Column(
        UUID(as_uuid=True),
        db.ForeignKey(
            "domains.id",
            ondelete="SET NULL",
        ),
        nullable=True,
        index=True,
    )

    # ---------------------------
    # Sender
    # ---------------------------

    sender_email = db.Column(
        db.String(254),
        nullable=False,
    )

    sender_name = db.Column(
        db.String(120),
        nullable=True,
    )

    reply_to = db.Column(
        db.String(254),
        nullable=True,
    )

    # ---------------------------
    # Recipients
    # ---------------------------

    recipients = db.Column(
        JSONB,
        nullable=False,
    )

    cc = db.Column(
        JSONB,
        nullable=False,
        default=list,
        server_default=db.text("'[]'::jsonb"),
    )

    bcc = db.Column(
        JSONB,
        nullable=False,
        default=list,
        server_default=db.text("'[]'::jsonb"),
    )

    # ---------------------------
    # Email content
    # ---------------------------

    subject = db.Column(
        db.String(255),
        nullable=False,
    )

    text_body = db.Column(
        db.Text,
        nullable=True,
    )

    html_body = db.Column(
        db.Text,
        nullable=True,
    )

    # ---------------------------
    # Idempotency
    # ---------------------------

    idempotency_key = db.Column(
        db.String(128),
        nullable=False,
    )

    request_hash = db.Column(
        db.String(64),
        nullable=False,
    )

    message_id = db.Column(
        db.String(255),
        nullable=False,
        unique=True,
    )

    # ---------------------------
    # Email source
    # ---------------------------

    source = db.Column(
        db.String(16),
        nullable=False,
        default="web",
        server_default="web",
    )

    # ---------------------------
    # Delivery status
    # ---------------------------

    status = db.Column(
        db.String(20),
        nullable=False,
        default="queued",
        server_default="queued",
    )

    attempts = db.Column(
        db.Integer,
        nullable=False,
        default=0,
        server_default="0",
    )

    error_code = db.Column(
        db.String(100),
        nullable=True,
    )

    smtp_response_code = db.Column(
        db.Integer,
        nullable=True,
    )

    # ---------------------------
    # Processing timestamps
    # ---------------------------

    processing_started_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    next_attempt_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    sent_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    delivered_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    failed_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
    )

    # ---------------------------
    # Data retention
    # ---------------------------

    content_expires_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
        index=True,
    )

    content_deleted_at = db.Column(
        db.DateTime(timezone=True),
        nullable=True,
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

    # ---------------------------
    # Attachments relationship
    # ---------------------------

    attachments = db.relationship(
        "EmailAttachment",
        back_populates="email_message",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
    )

    # ---------------------------
    # Message properties
    # ---------------------------

    @property
    def recipient_count(self) -> int:

        return (

            len(self.recipients or [])

            + len(self.cc or [])

            + len(self.bcc or [])

        )

    @property
    def is_queued(self) -> bool:

        return self.status == "queued"

    @property
    def is_sending(self) -> bool:

        return self.status == "sending"

    @property
    def is_sent(self) -> bool:

        return self.status in (
            "sent",
            "delivered",
        )

    @property
    def is_delivered(self) -> bool:

        return self.status == "delivered"

    @property
    def is_failed(self) -> bool:

        return self.status in (
            "failed",
            "bounced",
        )

    @property
    def is_uncertain(self) -> bool:

        return self.status == "uncertain"

    @property
    def has_attachments(self) -> bool:

        return bool(self.attachments)

    @property
    def is_content_deleted(self) -> bool:

        return self.content_deleted_at is not None