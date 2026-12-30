from __future__ import annotations

import hashlib
import json
import re
import uuid

from datetime import datetime, timedelta, timezone

from email_validator import (
    validate_email,
    EmailNotValidError,
)

from flask import current_app

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from extensions import db, get_celery

from models.user import User
from models.domain import Domain
from models.api_key import APIKey
from models.email_message import EmailMessage

from repositories.email_repository import EmailRepository

from services.attachment_service import PreparedAttachment
from services.quota_service import (
    QuotaService,
    QuotaError,
)

# ---------------------------
# Email send error
# ---------------------------

class EmailSendError(Exception):
    pass


# ---------------------------
# Email send service
# ---------------------------

class EmailSendService:

    MAX_RECIPIENTS = 20

    MAX_BODY_SIZE = 500_000

    IDEMPOTENCY_PATTERN = re.compile(
        r"[A-Za-z0-9._:-]{16,128}"
    )

    # ---------------------------
    # Normalize email
    # ---------------------------

    @staticmethod
    def normalize_email(value: str) -> str:

        if not isinstance(value, str):
            raise EmailSendError("invalid_email")

        try:

            result = validate_email(
                value.strip(),
                check_deliverability=False,
                allow_smtputf8=False,
            )

            return result.normalized

        except EmailNotValidError:

            raise EmailSendError(
                "invalid_email"
            ) from None

    # ---------------------------
    # Normalize recipients
    # ---------------------------

    @classmethod
    def normalize_recipients(
        cls,
        values: str | list[str] | None,
    ) -> list[str]:

        if values is None:
            return []

        if isinstance(values, str):

            values = re.split(
                r"[,;\n]+",
                values,
            )

        if not isinstance(values, list):

            raise EmailSendError(
                "invalid_email"
            )

        result = []

        for value in values:

            if not isinstance(value, str):
                raise EmailSendError("invalid_email")

            if value.strip():

                result.append(
                    cls.normalize_email(value)
                )

        return list(dict.fromkeys(result))

    # ---------------------------
    # Available domains
    # ---------------------------

    @staticmethod
    def get_domains(
        user_id: uuid.UUID,
    ) -> list[Domain]:

        return list(
            db.session.scalars(
                select(Domain)
                .where(
                    Domain.user_id == user_id,
                    Domain.is_verified.is_(True),
                    Domain.spf_verified.is_(True),
                    Domain.dkim_verified.is_(True),
                    Domain.dmarc_verified.is_(True),
                )
                .order_by(Domain.name.asc())
            ).all()
        )

    # ---------------------------
    # Validate message
    # ---------------------------

    @classmethod
    def validate_message(
        cls,
        *,
        sender_email: str,
        sender_name: str = "",
        recipients=None,
        cc=None,
        bcc=None,
        reply_to: str = "",
        subject: str,
        text_body: str = "",
        html_body: str = "",
    ) -> dict:

        sender_email = cls.normalize_email(
            sender_email
        )

        for value in (
            sender_name,
            reply_to,
            subject,
            text_body,
            html_body,
        ):

            if not isinstance(value, str):

                raise EmailSendError(
                    "invalid_message"
                )

        sender_name = sender_name.strip()
        subject = subject.strip()

        if (
            len(sender_name) > 120
            or "\r" in sender_name
            or "\n" in sender_name
        ):

            raise EmailSendError(
                "invalid_sender"
            )

        if (
            not subject
            or len(subject) > 255
            or "\r" in subject
            or "\n" in subject
        ):

            raise EmailSendError(
                "invalid_subject"
            )

        if not text_body.strip() and not html_body.strip():

            raise EmailSendError(
                "message_required"
            )

        if (
            len(text_body.encode("utf-8"))
            + len(html_body.encode("utf-8"))
            > cls.MAX_BODY_SIZE
        ):

            raise EmailSendError(
                "message_too_large"
            )

        recipients = cls.normalize_recipients(
            recipients
        )

        cc = cls.normalize_recipients(cc)

        bcc = cls.normalize_recipients(bcc)

        if not recipients:

            raise EmailSendError(
                "recipients_required"
            )

        seen = set(recipients)

        cc = [
            value for value in cc
            if value not in seen
        ]

        seen.update(cc)

        bcc = [
            value for value in bcc
            if value not in seen
        ]

        if (
            len(recipients)
            + len(cc)
            + len(bcc)
            > cls.MAX_RECIPIENTS
        ):

            raise EmailSendError(
                "too_many_recipients"
            )

        return {

            "sender_email": sender_email,

            "sender_name": sender_name or None,

            "reply_to": (
                cls.normalize_email(reply_to)
                if reply_to.strip()
                else None
            ),

            "recipients": recipients,

            "cc": cc,

            "bcc": bcc,

            "subject": subject,

            "text_body": text_body or None,

            "html_body": html_body or None,

        }

    # ---------------------------
    # Create queued email
    # ---------------------------

    @classmethod
    def create_message(
        cls,
        *,
        user_id: uuid.UUID,
        idempotency_key: str,
        source: str,
        values: dict,
        attachments: list[PreparedAttachment] | None = None,
        api_key_id: uuid.UUID | None = None,
    ) -> EmailMessage:

        if current_app.config.get("PREVIEW_ONLY"):

            raise EmailSendError(
                "permission_denied"
            )

        if (
            not isinstance(idempotency_key, str)
            or not cls.IDEMPOTENCY_PATTERN.fullmatch(
                idempotency_key
            )
        ):

            raise EmailSendError(
                "invalid_idempotency_key"
            )

        if source not in ("web", "api"):

            raise EmailSendError(
                "invalid_message"
            )

        attachments = attachments or []

        normalized = cls.validate_message(
            **values
        )

        fingerprint = {

            "message": normalized,

            "attachments": [
                {
                    "filename": item.filename,
                    "sha256": item.sha256,
                }
                for item in attachments
            ],

        }

        request_hash = hashlib.sha256(
            json.dumps(
                fingerprint,
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()

        try:

            # Serialize message creation per user.

            user = db.session.scalar(

                select(User)

                .where(User.id == user_id)

                .with_for_update()

                .execution_options(
                    populate_existing=True
                )

            )

            if (
                user is None
                or not user.is_active
                or not user.is_email_verified
            ):

                raise EmailSendError(
                    "permission_denied"
                )

            if source == "api":

                api_key = db.session.scalar(
                    select(APIKey)
                    .where(
                        APIKey.id == api_key_id,
                        APIKey.user_id == user_id,
                    )
                    .with_for_update()
                )

                if (
                    api_key is None
                    or not api_key.has_scope("emails:send")
                ):

                    raise EmailSendError(
                        "permission_denied"
                    )

            existing = EmailRepository.get_by_idempotency(
                user_id,
                idempotency_key,
            )

            if existing is not None:

                if existing.request_hash != request_hash:

                    raise EmailSendError(
                        "idempotency_conflict"
                    )

                db.session.commit()

                return existing

            # ---------------------------
            # Validate sending domain
            # ---------------------------

            domain_name = normalized[
                "sender_email"
            ].rsplit("@", 1)[1].lower()

            domain = db.session.scalar(
                select(Domain)
                .where(
                    Domain.user_id == user_id,
                    Domain.name == domain_name,
                )
                .with_for_update()
            )

            if domain is None or not domain.dns_ready:

                raise EmailSendError(
                    "sender_not_authorized"
                )

            # ---------------------------
            # Reserve email quota
            # ---------------------------

            recipient_count = (

                len(normalized["recipients"])

                + len(normalized["cc"])

                + len(normalized["bcc"])

            )

            try:

                QuotaService.reserve_locked(

                    user_id=user_id,

                    amount=recipient_count,

                )

            except QuotaError as exc:

                raise EmailSendError(
                    str(exc)
                ) from None

            message_uuid = uuid.uuid4()

            retention_days = int(
                current_app.config.get(
                    "EMAIL_RETENTION_DAYS",
                    30,
                )
            )

            message = EmailRepository.create(

                id=message_uuid,

                user_id=user_id,

                api_key_id=api_key_id,

                domain_id=domain.id,

                source=source,

                idempotency_key=idempotency_key,

                request_hash=request_hash,

                message_id=(
                    f"<{message_uuid.hex}@{domain.name}>"
                ),

                status="queued",

                content_expires_at=(
                    datetime.now(timezone.utc)
                    + timedelta(days=retention_days)
                ),

                **normalized,

            )

            for attachment in attachments:

                EmailRepository.add_attachment(

                    message_id=message_uuid,

                    filename=attachment.filename,

                    content_type=attachment.content_type,

                    size=attachment.size,

                    sha256=attachment.sha256,

                    content=attachment.content,

                )

            db.session.commit()

        except EmailSendError:

            db.session.rollback()

            raise

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.error(
                "Email creation failed"
            )

            raise EmailSendError(
                "operation_failed"
            ) from None

        # ---------------------------
        # Dispatch queued email
        # ---------------------------

        try:

            get_celery().send_task(

                "yeslek_mail.send_email",

                args=[str(message_uuid)],

                queue="yeslek-mail",

            )

        except Exception:

            # Message remains queued in PostgreSQL.
            # The recovery worker can dispatch it later.

            current_app.logger.error(
                "Email dispatch failed: %s",
                message_uuid,
            )

        return message