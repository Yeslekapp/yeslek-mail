from __future__ import annotations

import json
import smtplib
import ssl
import uuid

from email.message import EmailMessage

from email.utils import formataddr

from pathlib import Path

from typing import Any

from flask import current_app


# ---------------------------
# Email delivery error
# ---------------------------

class EmailDeliveryError(Exception):

    pass


# ---------------------------
# Email service
# ---------------------------

class EmailService:

    # ---------------------------
    # Load translations
    # ---------------------------

    @staticmethod
    def _get_translations(
        locale: str,
    ) -> dict[str, Any]:

        return EmailService._load_translations(

            locale=locale,

            section="auth",

        )

    # ---------------------------
    # Load translation section
    # ---------------------------

    @staticmethod
    def _load_translations(
        locale: str,
        section: str,
    ) -> dict[str, Any]:

        if locale not in ("fr", "en"):

            locale = "fr"

        path = (

            Path(current_app.root_path)

            / "l10n"

            / f"{locale}.json"

        )

        with path.open(

            "r",

            encoding="utf-8",

        ) as file:

            translations = json.load(file)

        result = translations[section]

        if not isinstance(result, dict):

            raise ValueError(
                "Invalid email translations"
            )

        return result

    # ---------------------------
    # Protect real email delivery
    # ---------------------------

    @staticmethod
    def _ensure_delivery_enabled() -> None:

        if current_app.config.get(
            "PREVIEW_ONLY",
            False,
        ):

            raise EmailDeliveryError(
                "Email delivery is disabled in preview mode"
            )

    # ---------------------------
    # SMTP configuration
    # ---------------------------

    @staticmethod
    def _get_smtp_config() -> dict[str, Any]:

        config = current_app.config

        host = config.get("SMTP_HOST")

        port = config["SMTP_PORT"]

        username = config.get("SMTP_USERNAME")

        password = config.get("SMTP_PASSWORD")

        from_email = config.get("SMTP_FROM_EMAIL")

        from_name = config["SMTP_FROM_NAME"]

        use_tls = config["SMTP_USE_TLS"]

        use_ssl = config["SMTP_USE_SSL"]

        timeout = config["SMTP_TIMEOUT_SECONDS"]

        # ---------------------------
        # Validate SMTP configuration
        # ---------------------------

        if not host or not from_email:

            raise EmailDeliveryError(
                "SMTP is not configured"
            )

        if bool(username) != bool(password):

            raise EmailDeliveryError(
                "SMTP credentials are incomplete"
            )

        if use_tls and use_ssl:

            raise EmailDeliveryError(
                "SMTP TLS and SSL cannot both be enabled"
            )

        if username and not (use_tls or use_ssl):

            raise EmailDeliveryError(
                "SMTP credentials require TLS or SSL"
            )

        if (
            config.get("APP_ENV") == "production"
            and not (use_tls or use_ssl)
        ):

            raise EmailDeliveryError(
                "Production OTP delivery requires TLS or SSL"
            )

        local_part, separator, domain = (
            from_email.rpartition("@")
        )

        if not local_part or not separator or not domain:

            raise EmailDeliveryError(
                "Invalid SMTP sender address"
            )

        if not 1 <= int(port) <= 65535:

            raise EmailDeliveryError(
                "Invalid SMTP port"
            )

        if not 1 <= int(timeout) <= 120:

            raise EmailDeliveryError(
                "Invalid SMTP timeout"
            )

        return {

            "host": host,

            "port": int(port),

            "username": username,

            "password": password,

            "from_email": from_email,

            "from_name": from_name,

            "use_tls": use_tls,

            "use_ssl": use_ssl,

            "timeout": int(timeout),

            "sender_domain": domain,

        }

    # ---------------------------
    # Validate recipient
    # ---------------------------

    @staticmethod
    def _validate_recipient(
        recipient: str,
    ) -> str:

        if not isinstance(recipient, str):

            raise EmailDeliveryError(
                "Invalid recipient"
            )

        recipient = recipient.strip()

        if (
            not recipient
            or len(recipient) > 320
            or "\r" in recipient
            or "\n" in recipient
        ):

            raise EmailDeliveryError(
                "Invalid recipient"
            )

        from email_validator import (
            validate_email,
            EmailNotValidError,
        )

        try:

            result = validate_email(

                recipient,

                check_deliverability=False,

                allow_smtputf8=False,

            )

        except EmailNotValidError:

            raise EmailDeliveryError(
                "Invalid recipient"
            ) from None

        return result.normalized

    # ---------------------------
    # Build email message
    # ---------------------------

    @classmethod
    def _build_message(
        cls,
        recipient: str,
        subject: str,
        body: str,
        challenge_id: uuid.UUID,
        purpose: str,
        smtp_config: dict[str, Any],
    ) -> EmailMessage:

        recipient = cls._validate_recipient(
            recipient
        )

        if not isinstance(
            challenge_id,
            uuid.UUID,
        ):

            raise EmailDeliveryError(
                "Invalid challenge identifier"
            )

        if purpose not in (
            "otp",
            "deletion",
        ):

            raise EmailDeliveryError(
                "Invalid email purpose"
            )

        if (
            not isinstance(subject, str)
            or not subject.strip()
            or len(subject) > 255
            or "\r" in subject
            or "\n" in subject
        ):

            raise EmailDeliveryError(
                "Invalid email subject"
            )

        if not isinstance(body, str) or not body.strip():

            raise EmailDeliveryError(
                "Invalid email body"
            )

        message = EmailMessage()

        message["From"] = formataddr(

            (

                smtp_config["from_name"],

                smtp_config["from_email"],

            )

        )

        message["To"] = recipient

        message["Subject"] = subject

        # ---------------------------
        # Stable message identifier
        # ---------------------------

        sender_domain = smtp_config[
            "sender_domain"
        ]

        message["Message-ID"] = (

            f"<{purpose}-{challenge_id.hex}"
            f"@{sender_domain}>"

        )

        message["Auto-Submitted"] = (
            "auto-generated"
        )

        message.set_content(body)

        return message

    # ---------------------------
    # SMTP delivery
    # ---------------------------

    @staticmethod
    def _send_message(
        message: EmailMessage,
        smtp_config: dict[str, Any],
    ) -> None:

        connection = None

        try:

            tls_context = ssl.create_default_context()

            options = {

                "host": smtp_config["host"],

                "port": smtp_config["port"],

                "timeout": smtp_config["timeout"],

            }

            # ---------------------------
            # Open SMTP connection
            # ---------------------------

            if smtp_config["use_ssl"]:

                connection = smtplib.SMTP_SSL(

                    **options,

                    context=tls_context,

                )

            else:

                connection = smtplib.SMTP(

                    **options,

                )

            connection.ehlo_or_helo_if_needed()

            # ---------------------------
            # STARTTLS
            # ---------------------------

            if (
                smtp_config["use_tls"]
                and not smtp_config["use_ssl"]
            ):

                connection.starttls(

                    context=tls_context,

                )

                connection.ehlo()

            # ---------------------------
            # SMTP authentication
            # ---------------------------

            if smtp_config["username"]:

                connection.login(

                    smtp_config["username"],

                    smtp_config["password"],

                )

            # ---------------------------
            # Deliver email
            # ---------------------------

            refused = connection.send_message(

                message,

            )

            if refused:

                raise EmailDeliveryError(
                    "SMTP delivery was refused"
                )

        except (
            smtplib.SMTPException,
            OSError,
            ValueError,
        ) as error:

            current_app.logger.warning(

                "SMTP delivery failed: %s",

                type(error).__name__,

            )

            raise EmailDeliveryError(
                "Unable to deliver email"
            ) from None

        finally:

            # ---------------------------
            # Close SMTP connection
            # ---------------------------

            if connection is not None:

                try:

                    connection.quit()

                except (
                    smtplib.SMTPException,
                    OSError,
                ):

                    connection.close()

    # ---------------------------
    # Send login OTP
    # ---------------------------

    @classmethod
    def send_login_otp(
        cls,
        recipient: str,
        code: str,
        challenge_id: uuid.UUID,
        locale: str = "fr",
    ) -> None:

        cls._ensure_delivery_enabled()

        config = current_app.config

        if (
            not isinstance(code, str)
            or len(code) != config["OTP_LENGTH"]
            or not code.isascii()
            or not code.isdigit()
        ):

            raise EmailDeliveryError(
                "Invalid login OTP"
            )

        try:

            smtp_config = cls._get_smtp_config()

            translations = cls._get_translations(
                locale
            )

            # ---------------------------
            # Prepare translated content
            # ---------------------------

            subject = translations[
                "otp_mail_subject"
            ]

            body = translations[
                "otp_mail_body"
            ].format(

                code=code,

                minutes=(

                    config["OTP_EXPIRATION_SECONDS"] // 60

                ),

            )

            # ---------------------------
            # Build OTP email
            # ---------------------------

            message = cls._build_message(

                recipient=recipient,

                subject=subject,

                body=body,

                challenge_id=challenge_id,

                purpose="otp",

                smtp_config=smtp_config,

            )

            cls._send_message(

                message,

                smtp_config,

            )

        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
        ) as error:

            current_app.logger.warning(

                "OTP email preparation failed: %s",

                type(error).__name__,

            )

            raise EmailDeliveryError(
                "Unable to deliver OTP email"
            ) from None

    # ---------------------------
    # Send account deletion OTP
    # ---------------------------

    @classmethod
    def send_deletion_otp(
        cls,
        recipient: str,
        code: str,
        challenge_id: uuid.UUID,
        locale: str = "fr",
    ) -> None:

        cls._ensure_delivery_enabled()

        if (
            not isinstance(code, str)
            or len(code) != 6
            or not code.isascii()
            or not code.isdigit()
        ):

            raise EmailDeliveryError(
                "Invalid deletion OTP"
            )

        try:

            smtp_config = cls._get_smtp_config()

            translations = cls._load_translations(

                locale=locale,

                section="settings",

            )

            # ---------------------------
            # Prepare deletion email
            # ---------------------------

            subject = translations[
                "deletion_mail_subject"
            ]

            body = translations[
                "deletion_mail_body"
            ].format(

                code=code,

            )

            message = cls._build_message(

                recipient=recipient,

                subject=subject,

                body=body,

                challenge_id=challenge_id,

                purpose="deletion",

                smtp_config=smtp_config,

            )

            # ---------------------------
            # Send confirmation code
            # ---------------------------

            cls._send_message(

                message,

                smtp_config,

            )

        except (
            OSError,
            ValueError,
            KeyError,
            IndexError,
            TypeError,
        ) as error:

            current_app.logger.warning(

                "Deletion email preparation failed: %s",

                type(error).__name__,

            )

            raise EmailDeliveryError(
                "Unable to deliver deletion OTP"
            ) from None