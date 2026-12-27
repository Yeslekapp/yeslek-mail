from __future__ import annotations

import uuid

import requests

from email_validator import (
    EmailNotValidError,
    validate_email,
)

from flask import current_app

from redis.exceptions import RedisError

from extensions import get_redis


# ---------------------------
# Brevo delivery error
# ---------------------------

class BrevoDeliveryError(Exception):

    pass


# ---------------------------
# Brevo OTP service
# ---------------------------

class BrevoService:

    API_URL = (
        "https://api.brevo.com/v3/smtp/email"
    )

    # ---------------------------
    # Validate email
    # ---------------------------

    @staticmethod
    def _validate_email(
        email: str,
    ) -> str:

        try:

            result = validate_email(

                email,

                check_deliverability=False,

                allow_smtputf8=False,

            )

            return result.normalized

        except (
            EmailNotValidError,
            TypeError,
            ValueError,
        ):

            raise BrevoDeliveryError(
                "Invalid email address"
            ) from None

    # ---------------------------
    # Validate allowed recipient
    # ---------------------------

    @staticmethod
    def _validate_recipient(
        recipient: str,
    ) -> None:

        allowed_email = current_app.config.get(

            "AUTH_ALLOWED_EMAIL",

            "",

        )

        if (
            not isinstance(allowed_email, str)
            or not allowed_email.strip()
            or recipient.strip().casefold()
            != allowed_email.strip().casefold()
        ):

            raise BrevoDeliveryError(
                "OTP recipient is not authorized"
            )

    # ---------------------------
    # Validate OTP
    # ---------------------------

    @staticmethod
    def _validate_code(
        code: str,
    ) -> None:

        length = int(

            current_app.config["OTP_LENGTH"]

        )

        if (
            not isinstance(code, str)
            or len(code) != length
            or not code.isascii()
            or not code.isdigit()
        ):

            raise BrevoDeliveryError(
                "Invalid OTP code"
            )

    # ---------------------------
    # Delivery idempotency
    # ---------------------------

    @staticmethod
    def _delivery_key(
        challenge_id: uuid.UUID,
    ) -> str:

        return (

            "yeslek-mail:brevo:otp:"

            f"{challenge_id}"

        )

    # ---------------------------
    # Reserve delivery
    # ---------------------------

    @classmethod
    def _reserve_delivery(
        cls,
        challenge_id: uuid.UUID,
    ) -> bool:

        key = cls._delivery_key(
            challenge_id
        )

        try:

            redis_client = get_redis()

            reserved = redis_client.set(

                key,

                "pending",

                nx=True,

                ex=86400,

            )

            if reserved:

                return True

            status = redis_client.get(key)

            if status in (
                "sent",
                b"sent",
            ):

                return False

            raise BrevoDeliveryError(
                "OTP delivery already attempted"
            )

        except (
            RedisError,
            RuntimeError,
        ):

            raise BrevoDeliveryError(
                "OTP delivery storage unavailable"
            ) from None

    # ---------------------------
    # Mark delivery status
    # ---------------------------

    @classmethod
    def _mark_delivery(
        cls,
        challenge_id: uuid.UUID,
        status: str,
    ) -> None:

        try:

            redis_client = get_redis()

            redis_client.set(

                cls._delivery_key(
                    challenge_id
                ),

                status,

                xx=True,

                keepttl=True,

            )

        except (
            RedisError,
            RuntimeError,
        ):

            current_app.logger.warning(

                "Unable to update OTP delivery status"

            )

    # ---------------------------
    # Build OTP email
    # ---------------------------

    @staticmethod
    def _build_message(
        code: str,
    ) -> tuple[str, str, str]:

        expiration = int(

            current_app.config[
                "OTP_EXPIRATION_SECONDS"
            ]

        )

        subject = (
            "Yeslek Mail - Verification code"
        )

        text_content = (

            f"Your verification code is: {code}\n\n"

            f"This code expires in {expiration} seconds.\n"

            "Do not share this code with anyone.\n\n"

            "If you did not request this code, "

            "you can ignore this email.\n\n"

            "Yeslek Mail"

        )

        html_content = f"""
<!DOCTYPE html>
<html lang="en">

<head>

    <meta charset="UTF-8">

    <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
    >

    <title>Yeslek Mail</title>

</head>

<body style="
    margin:0;
    padding:24px;
    background:#f4f6f9;
    font-family:Arial,sans-serif;
    color:#111827;
">

    <div style="
        max-width:480px;
        margin:24px auto;
        padding:32px;
        background:#ffffff;
        border:1px solid #e5e7eb;
        border-radius:16px;
    ">

        <h2 style="
            margin:0 0 24px;
            font-size:24px;
            color:#111827;
        ">
            Yeslek Mail
        </h2>

        <p style="
            font-size:16px;
        ">
            Your verification code is:
        </p>

        <div style="
            margin:24px 0;
            padding:24px 12px;
            background:#f3f4f6;
            border-radius:12px;
            text-align:center;
            font-size:36px;
            font-weight:bold;
            letter-spacing:8px;
        ">
            {code}
        </div>

        <p style="
            font-size:14px;
            color:#4b5563;
        ">
            This code expires in {expiration} seconds.
        </p>

        <p style="
            font-size:14px;
            color:#4b5563;
        ">
            Do not share this code with anyone.
        </p>

        <hr style="
            margin:24px 0;
            border:0;
            border-top:1px solid #e5e7eb;
        ">

        <p style="
            font-size:12px;
            line-height:1.6;
            color:#6b7280;
        ">
            If you did not request this code,
            you can ignore this email.
        </p>

    </div>

</body>

</html>
"""

        return (

            subject,

            text_content,

            html_content,

        )

    # ---------------------------
    # Send login OTP
    # ---------------------------

    @classmethod
    def send_login_otp(
        cls,
        recipient: str,
        code: str,
        challenge_id: uuid.UUID,
        locale: str = "en",
    ) -> None:

        config = current_app.config

        # ---------------------------
        # Protect real authentication
        # ---------------------------

        if config.get(
            "PREVIEW_ONLY",
            False,
        ):

            raise BrevoDeliveryError(
                "Brevo is disabled in preview mode"
            )

        # ---------------------------
        # Validate challenge
        # ---------------------------

        if not isinstance(
            challenge_id,
            uuid.UUID,
        ):

            raise BrevoDeliveryError(
                "Invalid OTP challenge"
            )

        # ---------------------------
        # Validate recipient
        # ---------------------------

        recipient = cls._validate_email(
            recipient
        )

        cls._validate_recipient(
            recipient
        )

        # ---------------------------
        # Validate verification code
        # ---------------------------

        cls._validate_code(code)

        # ---------------------------
        # Brevo configuration
        # ---------------------------

        api_key = config.get(
            "BREVO_API_KEY"
        )

        sender_email = config.get(
            "BREVO_FROM_EMAIL"
        )

        sender_name = config.get(
            "BREVO_FROM_NAME",
            "Yeslek Mail",
        )

        timeout = config.get(
            "BREVO_TIMEOUT_SECONDS",
            10,
        )

        # ---------------------------
        # Validate API key
        # ---------------------------

        if (
            not isinstance(api_key, str)
            or not api_key.strip()
        ):

            raise BrevoDeliveryError(
                "Brevo API key is not configured"
            )

        # ---------------------------
        # Validate sender configuration
        # ---------------------------

        if (
            not isinstance(sender_email, str)
            or not sender_email.strip()
        ):

            raise BrevoDeliveryError(
                "Brevo sender is not configured"
            )

        if (
            not isinstance(sender_name, str)
            or not sender_name.strip()
        ):

            raise BrevoDeliveryError(
                "Brevo sender name is not configured"
            )

        sender_email = cls._validate_email(
            sender_email
        )

        # ---------------------------
        # Validate timeout
        # ---------------------------

        if (
            type(timeout) is not int
            or not 1 <= timeout <= 60
        ):

            raise BrevoDeliveryError(
                "Invalid Brevo timeout"
            )

        # ---------------------------
        # Build email content
        # ---------------------------

        (
            subject,
            text_content,
            html_content,
        ) = cls._build_message(code)

        # ---------------------------
        # Request headers
        # ---------------------------

        headers = {

            "accept": "application/json",

            "content-type": "application/json",

            "api-key": api_key.strip(),

        }

        # ---------------------------
        # Request payload
        # ---------------------------

        payload = {

            "sender": {

                "name": sender_name.strip(),

                "email": sender_email,

            },

            "to": [

                {

                    "email": recipient,

                },

            ],

            "subject": subject,

            "textContent": text_content,

            "htmlContent": html_content,

            "tags": [

                "yeslek-mail-login-otp",

            ],

        }

        # ---------------------------
        # Prevent duplicate delivery
        # ---------------------------

        if not cls._reserve_delivery(
            challenge_id
        ):

            return

        # ---------------------------
        # Send through Brevo
        # ---------------------------

        try:

            response = requests.post(

                cls.API_URL,

                headers=headers,

                json=payload,

                timeout=(3, timeout),

                allow_redirects=False,

            )

        except requests.RequestException:

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            current_app.logger.warning(

                "Brevo OTP request failed"

            )

            raise BrevoDeliveryError(
                "OTP delivery unavailable"
            ) from None

        # ---------------------------
        # Validate HTTP response
        # ---------------------------

        if response.status_code != 201:

            cls._mark_delivery(

                challenge_id,

                (
                    "unknown"
                    if response.status_code >= 500
                    else "failed"
                ),

            )

            current_app.logger.warning(

                "Brevo OTP rejected: HTTP %s",

                response.status_code,

            )

            raise BrevoDeliveryError(
                "OTP delivery rejected"
            )

        # ---------------------------
        # Decode Brevo response
        # ---------------------------

        try:

            result = response.json()

        except ValueError:

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            raise BrevoDeliveryError(
                "Invalid Brevo response"
            ) from None

        # ---------------------------
        # Validate message identifier
        # ---------------------------

        if (

            not isinstance(result, dict)

            or not isinstance(
                result.get("messageId"),
                str,
            )

            or not result["messageId"].strip()

        ):

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            raise BrevoDeliveryError(
                "Missing Brevo message identifier"
            )

        # ---------------------------
        # Mark successful delivery
        # ---------------------------

        cls._mark_delivery(

            challenge_id,

            "sent",

        )

        # ---------------------------
        # Secure logging
        # ---------------------------

        current_app.logger.info(

            "Login OTP accepted by Brevo"

        )