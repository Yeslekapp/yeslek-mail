from __future__ import annotations

import uuid

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update, or_

from flask import current_app

from extensions import db

from models.user import User
from models.domain import Domain
from models.api_key import APIKey
from models.email_message import EmailMessage
from models.email_attachment import EmailAttachment

from repositories.email_repository import EmailRepository

from services.smtp_service import (
    SMTPService,
    SMTPDeliveryError,
)


# ---------------------------
# Register email tasks
# ---------------------------

def register_email_tasks(celery):

    # ---------------------------
    # Send email task
    # ---------------------------

    @celery.task(
        name="yeslek_mail.send_email",
        acks_late=True,
        reject_on_worker_lost=True,
        ignore_result=True,
    )
    def send_email(message_id: str):

        if current_app.config.get("PREVIEW_ONLY"):
            return

        try:

            message_uuid = uuid.UUID(message_id)

        except (ValueError, TypeError):

            return

        now = datetime.now(timezone.utc)

        try:

            message = EmailRepository.get_by_id(
                message_uuid,
                for_update=True,
            )

            if message is None:

                db.session.rollback()

                return

            if message.status != "queued":

                db.session.rollback()

                return

            if (
                message.next_attempt_at
                and message.next_attempt_at > now
            ):

                db.session.rollback()

                return

            user = db.session.get(
                User,
                message.user_id,
            )

            domain = (
                db.session.get(
                    Domain,
                    message.domain_id,
                )
                if message.domain_id
                else None
            )

            api_key = (
                db.session.get(
                    APIKey,
                    message.api_key_id,
                )
                if message.api_key_id
                else None
            )

            authorized = (

                user is not None

                and user.is_active

                and user.is_email_verified

                and domain is not None

                and domain.user_id == message.user_id

                and domain.dns_ready

                and domain.name == (
                    message.sender_email
                    .rsplit("@", 1)[1]
                    .lower()
                )

                and (
                    message.source == "web"
                    or (
                        api_key is not None
                        and api_key.user_id == message.user_id
                        and api_key.has_scope("emails:send")
                    )
                )

            )

            if not authorized:

                message.status = "failed"

                message.error_code = "permission_denied"

                message.failed_at = now

                db.session.commit()

                return

            if (
                message.content_deleted_at
                or (
                    message.content_expires_at
                    and message.content_expires_at <= now
                )
            ):

                message.status = "failed"

                message.error_code = "content_expired"

                message.failed_at = now

                db.session.commit()

                return

            message.status = "sending"

            message.attempts += 1

            message.processing_started_at = now

            message.next_attempt_at = None

            db.session.commit()

        except Exception:

            db.session.rollback()

            raise

        # ---------------------------
        # Send through SMTP
        # ---------------------------

        try:

            message = EmailRepository.get_by_id(
                message_uuid
            )

            if message is None:

                return

            smtp_code = SMTPService.send(message)

        except SMTPDeliveryError as exc:

            db.session.rollback()

            message = EmailRepository.get_by_id(
                message_uuid,
                for_update=True,
            )

            if message is None:

                db.session.rollback()

                return

            if message.status != "sending":

                db.session.rollback()

                return

            message.error_code = exc.code

            message.smtp_response_code = exc.smtp_code

            now = datetime.now(timezone.utc)

            if exc.uncertain:

                message.status = "uncertain"

            elif exc.retryable and message.attempts < 3:

                message.status = "queued"

                message.next_attempt_at = (
                    now + timedelta(
                        seconds=60 * message.attempts
                    )
                )

            else:

                message.status = "failed"

                message.failed_at = now

            db.session.commit()

            return

        except Exception:

            db.session.rollback()

            message = EmailRepository.get_by_id(
                message_uuid,
                for_update=True,
            )

            if message and message.status == "sending":

                message.status = "uncertain"

                message.error_code = "processing_error"

                db.session.commit()

            else:

                db.session.rollback()

            return

        # ---------------------------
        # Mark accepted by SMTP
        # ---------------------------

        db.session.rollback()

        message = EmailRepository.get_by_id(
            message_uuid,
            for_update=True,
        )

        if message and message.status == "sending":

            message.status = "sent"

            message.smtp_response_code = smtp_code

            message.sent_at = datetime.now(
                timezone.utc
            )

            message.error_code = None

            db.session.commit()

        else:

            db.session.rollback()

    # ---------------------------
    # Recover queued messages
    # ---------------------------

    @celery.task(
        name="yeslek_mail.recover_emails",
        ignore_result=True,
    )
    def recover_emails():

        if current_app.config.get("PREVIEW_ONLY"):
            return

        now = datetime.now(timezone.utc)

        # Do not automatically resend messages
        # whose SMTP result is unknown.

        db.session.execute(
            update(EmailMessage)
            .where(
                EmailMessage.status == "sending",
                EmailMessage.processing_started_at
                < now - timedelta(minutes=30),
            )
            .values(
                status="uncertain",
                error_code="processing_timeout",
            )
        )

        message_ids = list(
            db.session.scalars(
                select(EmailMessage.id)
                .where(
                    EmailMessage.status == "queued",
                    or_(
                        EmailMessage.next_attempt_at.is_(None),
                        EmailMessage.next_attempt_at <= now,
                    ),
                )
                .order_by(
                    EmailMessage.created_at.asc()
                )
                .limit(200)
            ).all()
        )

        db.session.commit()

        for message_id in message_ids:

            celery.send_task(
                "yeslek_mail.send_email",
                args=[str(message_id)],
                queue="yeslek-mail",
            )

    # ---------------------------
    # Delete expired content
    # ---------------------------

    @celery.task(
        name="yeslek_mail.cleanup_emails",
        ignore_result=True,
    )
    def cleanup_emails():

        if current_app.config.get("PREVIEW_ONLY"):
            return

        now = datetime.now(timezone.utc)

        messages = list(
            db.session.scalars(
                select(EmailMessage)
                .where(
                    EmailMessage.content_expires_at <= now,
                    EmailMessage.content_deleted_at.is_(None),
                    EmailMessage.status.in_((
                        "sent",
                        "delivered",
                        "failed",
                        "bounced",
                        "uncertain",
                    )),
                )
                .limit(200)
                .with_for_update(skip_locked=True)
            ).all()
        )

        for message in messages:

            db.session.execute(
                update(EmailAttachment)
                .where(
                    EmailAttachment.email_message_id
                    == message.id
                )
                .values(content=None)
            )

            message.text_body = None

            message.html_body = None

            message.subject = ""

            message.recipients = []

            message.cc = []

            message.bcc = []

            message.reply_to = None

            message.content_deleted_at = now

        db.session.commit()