from __future__ import annotations

import smtplib
import ssl

from email.message import EmailMessage as MIMEMessage
from email.utils import formataddr, formatdate

from flask import current_app


# ---------------------------
# SMTP errors
# ---------------------------

class SMTPDeliveryError(Exception):

    def __init__(
        self,
        code: str,
        *,
        uncertain: bool = False,
        retryable: bool = False,
        smtp_code: int | None = None,
    ):

        super().__init__(code)

        self.code = code
        self.uncertain = uncertain
        self.retryable = retryable
        self.smtp_code = smtp_code


# ---------------------------
# SMTP service
# ---------------------------

class SMTPService:

    @staticmethod
    def send(message) -> int:

        config = current_app.config

        host = config.get("SMTP_HOST")
        port = int(config.get("SMTP_PORT", 587))

        username = config.get("SMTP_USERNAME")
        password = config.get("SMTP_PASSWORD")

        use_tls = config.get("SMTP_USE_TLS", True)
        use_ssl = config.get("SMTP_USE_SSL", False)

        timeout = int(
            config.get("SMTP_TIMEOUT_SECONDS", 20)
        )

        if not host or (use_tls and use_ssl):

            raise SMTPDeliveryError(
                "smtp_configuration_error"
            )

        if username and not (use_tls or use_ssl):

            raise SMTPDeliveryError(
                "smtp_insecure_authentication"
            )

        # ---------------------------
        # Build MIME message
        # ---------------------------

        mime = MIMEMessage()

        mime["From"] = formataddr((
            message.sender_name or "",
            message.sender_email,
        ))

        mime["To"] = ", ".join(message.recipients)

        if message.cc:
            mime["Cc"] = ", ".join(message.cc)

        if message.reply_to:
            mime["Reply-To"] = message.reply_to

        mime["Subject"] = message.subject

        mime["Message-ID"] = message.message_id

        mime["Date"] = formatdate(localtime=False)

        mime.set_content(message.text_body or "")

        if message.html_body:

            mime.add_alternative(
                message.html_body,
                subtype="html",
            )

        for attachment in message.attachments:

            if attachment.content is None:

                raise SMTPDeliveryError(
                    "attachment_unavailable"
                )

            main_type, sub_type = (
                attachment.content_type.split("/", 1)
            )

            mime.add_attachment(
                attachment.content,
                maintype=main_type,
                subtype=sub_type,
                filename=attachment.filename,
            )

        recipients = list(dict.fromkeys(
            message.recipients
            + message.cc
            + message.bcc
        ))

        # ---------------------------
        # SMTP connection
        # ---------------------------

        context = ssl.create_default_context()

        server = None

        data_started = False

        try:

            if use_ssl:

                server = smtplib.SMTP_SSL(
                    host,
                    port,
                    timeout=timeout,
                    context=context,
                )

            else:

                server = smtplib.SMTP(
                    host,
                    port,
                    timeout=timeout,
                )

                server.ehlo()

                if use_tls:

                    server.starttls(context=context)
                    server.ehlo()

            if username:

                server.login(
                    username,
                    password or "",
                )

            # ---------------------------
            # SMTP envelope
            # ---------------------------

            code, _ = server.mail(
                message.sender_email
            )

            if code != 250:

                raise SMTPDeliveryError(
                    "smtp_sender_rejected",
                    retryable=400 <= code < 500,
                    smtp_code=code,
                )

            for recipient in recipients:

                code, _ = server.rcpt(recipient)

                if code not in (250, 251):

                    raise SMTPDeliveryError(
                        "smtp_recipient_rejected",
                        retryable=400 <= code < 500,
                        smtp_code=code,
                    )

            # ---------------------------
            # Submit message
            # ---------------------------

            data_started = True

            code, _ = server.data(
                mime.as_bytes(
                    policy=mime.policy.clone(
                        linesep="\r\n"
                    )
                )
            )

            if code != 250:

                raise SMTPDeliveryError(
                    "smtp_message_rejected",
                    retryable=400 <= code < 500,
                    smtp_code=code,
                )

            return code

        except SMTPDeliveryError:

            raise

        except smtplib.SMTPResponseException as exc:

            raise SMTPDeliveryError(
                "smtp_response_error",
                retryable=400 <= exc.smtp_code < 500,
                smtp_code=exc.smtp_code,
            ) from None

        except (OSError, smtplib.SMTPException):

            raise SMTPDeliveryError(
                "smtp_connection_error",
                uncertain=data_started,
                retryable=not data_started,
            ) from None

        finally:

            if server is not None:

                try:
                    server.close()

                except OSError:
                    pass