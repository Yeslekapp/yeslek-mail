from __future__ import annotations

import json
import uuid

from html import escape
from pathlib import Path
from urllib.parse import urlsplit

import requests

from email_validator import (
    EmailNotValidError,
    validate_email,
)

from flask import current_app

from redis.exceptions import RedisError

from extensions import get_redis


# ---------------------------
# Yeslek Mail delivery error
# ---------------------------

class YeslekMailDeliveryError(Exception):

    pass


# ---------------------------
# Yeslek Mail OTP service
# ---------------------------

class YeslekMailService:

    DELIVERY_TTL = 86400

    # ---------------------------
    # Validate email
    # ---------------------------

    @staticmethod
    def _validate_email(
        email: str,
    ) -> str:

        if (
            not isinstance(email, str)
            or not email.strip()
            or len(email) > 254
        ):

            raise YeslekMailDeliveryError(
                "Invalid email address"
            )

        try:

            result = validate_email(

                email.strip(),

                check_deliverability=False,

                allow_smtputf8=False,

            )

            return result.normalized

        except (
            EmailNotValidError,
            TypeError,
            ValueError,
        ):

            raise YeslekMailDeliveryError(
                "Invalid email address"
            ) from None

    # ---------------------------
    # Validate recipient
    # ---------------------------

    @classmethod
    def _validate_recipient(
        cls,
        recipient: str,
    ) -> None:

        cls._validate_email(
            recipient
        )

    # ---------------------------
    # Validate OTP
    # ---------------------------

    @staticmethod
    def _validate_code(
        code: str,
    ) -> None:

        length = int(

            current_app.config[
                "OTP_LENGTH"
            ]

        )

        if (
            not isinstance(code, str)
            or len(code) != length
            or not code.isascii()
            or not code.isdigit()
        ):

            raise YeslekMailDeliveryError(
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
            "yeslek-mail:api:otp:"
            f"{challenge_id}"
        )

    # ---------------------------
    # API idempotency key
    # ---------------------------

    @staticmethod
    def _idempotency_key(
        challenge_id: uuid.UUID,
    ) -> str:

        return (
            f"yeslek-login-otp-{challenge_id.hex}"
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

                ex=cls.DELIVERY_TTL,

            )

            if reserved:

                return True

            status = redis_client.get(key)

            if status in (
                "accepted",
                b"accepted",
            ):

                return False

            raise YeslekMailDeliveryError(
                "OTP delivery already attempted"
            )

        except (
            RedisError,
            RuntimeError,
        ):

            raise YeslekMailDeliveryError(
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
    # Load email translations
    # ---------------------------

    @staticmethod
    def _get_translations(
        locale: str,
    ) -> tuple[str, dict[str, str]]:

        language = (
            locale
            if locale in ("fr", "en")
            else "en"
        )

        path = (

            Path(current_app.root_path)

            / "l10n"

            / f"{language}.json"

        )

        try:

            with path.open(
                "r",
                encoding="utf-8",
            ) as file:

                translations = json.load(file)

            values = translations[
                "otp_email"
            ]

            required_keys = (

                "subject",

                "brand",

                "verification_code",

                "expiration",

                "security_notice",

                "ignore_notice",

            )

            if not isinstance(values, dict):

                raise ValueError(
                    "Invalid OTP translations"
                )

            if not all(

                isinstance(values.get(key), str)

                and values[key].strip()

                for key in required_keys

            ):

                raise ValueError(
                    "Incomplete OTP translations"
                )

            return language, values

        except (
            OSError,
            ValueError,
            KeyError,
            TypeError,
        ):

            raise YeslekMailDeliveryError(
                "OTP email translations unavailable"
            ) from None

    # ---------------------------
    # Build OTP email
    # ---------------------------

    @classmethod
    def _build_message(
        cls,
        code: str,
        locale: str = "en",
    ) -> tuple[str, str, str]:

        cls._validate_code(code)

        expiration = int(

            current_app.config[
                "OTP_EXPIRATION_SECONDS"
            ]

        )

        language, translations = (
            cls._get_translations(locale)
        )

        subject = translations[
            "subject"
        ]

        brand = translations[
            "brand"
        ]

        verification_code = translations[
            "verification_code"
        ]

        try:

            expiration_text = translations[
                "expiration"
            ].format(
                seconds=expiration
            )

        except (
            KeyError,
            ValueError,
            IndexError,
        ):

            raise YeslekMailDeliveryError(
                "Invalid OTP expiration translation"
            ) from None

        security_notice = translations[
            "security_notice"
        ]

        ignore_notice = translations[
            "ignore_notice"
        ]

        text_content = (

            f"{verification_code} {code}\n\n"

            f"{expiration_text}\n\n"

            f"{security_notice}\n\n"

            f"{ignore_notice}\n\n"

            f"{brand}"

        )

        html_content = f"""
<!DOCTYPE html>
<html lang="{escape(language)}">

<head>

    <meta charset="UTF-8">

    <meta
        name="viewport"
        content="width=device-width, initial-scale=1.0"
    >

    <title>{escape(brand)}</title>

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
            {escape(brand)}
        </h2>

        <p style="
            font-size:16px;
        ">
            {escape(verification_code)}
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
            {escape(code)}
        </div>

        <p style="
            font-size:14px;
            color:#4b5563;
        ">
            {escape(expiration_text)}
        </p>

        <p style="
            font-size:14px;
            color:#4b5563;
        ">
            {escape(security_notice)}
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
            {escape(ignore_notice)}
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
    # Validate API configuration
    # ---------------------------

    @classmethod
    def _get_api_config(
        cls,
    ) -> tuple[str, str, str, str, int]:

        config = current_app.config

        api_url = config.get(
            "YESLEK_MAIL_API_URL",
            "",
        )

        api_key = config.get(
            "YESLEK_MAIL_API_KEY",
            "",
        )

        sender_email = config.get(
            "YESLEK_MAIL_FROM_EMAIL",
            "",
        )

        sender_name = config.get(
            "YESLEK_MAIL_FROM_NAME",
            "Yeslek Mail",
        )

        timeout = config.get(
            "YESLEK_MAIL_TIMEOUT_SECONDS",
            30,
        )

        # ---------------------------
        # Validate API URL
        # ---------------------------

        if (
            not isinstance(api_url, str)
            or not api_url.strip()
        ):

            raise YeslekMailDeliveryError(
                "Yeslek Mail API URL is not configured"
            )

        api_url = api_url.strip().rstrip("/")

        try:

            parsed_url = urlsplit(api_url)

            hostname = parsed_url.hostname

            port = parsed_url.port

        except ValueError:

            raise YeslekMailDeliveryError(
                "Invalid Yeslek Mail API URL"
            ) from None

        if (
            parsed_url.scheme not in ("http", "https")
            or not hostname
            or parsed_url.username is not None
            or parsed_url.password is not None
            or parsed_url.query
            or parsed_url.fragment
            or (port is not None and port == 0)
        ):

            raise YeslekMailDeliveryError(
                "Invalid Yeslek Mail API URL"
            )

        if parsed_url.scheme != "https":

            if (
                config.get("APP_ENV")
                not in ("development", "testing")

                or hostname not in (
                    "127.0.0.1",
                    "localhost",
                    "::1",
                )
            ):

                raise YeslekMailDeliveryError(
                    "Yeslek Mail API requires HTTPS"
                )

        # ---------------------------
        # Validate API key
        # ---------------------------

        if (
            not isinstance(api_key, str)
            or not api_key.strip()
            or not api_key.isascii()
            or any(
                char.isspace()
                for char in api_key
            )
        ):

            raise YeslekMailDeliveryError(
                "Yeslek Mail API key is invalid"
            )

        # ---------------------------
        # Validate sender
        # ---------------------------

        sender_email = cls._validate_email(
            sender_email
        )

        if (
            not isinstance(sender_name, str)
            or not sender_name.strip()
            or len(sender_name) > 120
            or "\r" in sender_name
            or "\n" in sender_name
        ):

            raise YeslekMailDeliveryError(
                "Invalid sender name"
            )

        # ---------------------------
        # Validate timeout
        # ---------------------------

        if (
            type(timeout) is not int
            or not 1 <= timeout <= 60
        ):

            raise YeslekMailDeliveryError(
                "Invalid Yeslek Mail timeout"
            )

        return (

            api_url,

            api_key,

            sender_email,

            sender_name.strip(),

            timeout,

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

            raise YeslekMailDeliveryError(
                "Yeslek Mail is disabled in preview mode"
            )

        # ---------------------------
        # Validate challenge
        # ---------------------------

        if not isinstance(
            challenge_id,
            uuid.UUID,
        ):

            raise YeslekMailDeliveryError(
                "Invalid OTP challenge"
            )

        # ---------------------------
        # Validate recipient and OTP
        # ---------------------------

        recipient = cls._validate_email(
            recipient
        )

        cls._validate_recipient(
            recipient
        )

        cls._validate_code(code)

        # ---------------------------
        # Load API configuration
        # ---------------------------

        (
            api_url,

            api_key,

            sender_email,

            sender_name,

            timeout,

        ) = cls._get_api_config()

        # ---------------------------
        # Build OTP message
        # ---------------------------

        (
            subject,

            text_content,

            html_content,

        ) = cls._build_message(
            code,
            locale,
        )

        # ---------------------------
        # API endpoint
        # ---------------------------

        endpoint = (
            f"{api_url}/emails/send"
        )

        # ---------------------------
        # Request headers
        # ---------------------------

        headers = {

            "Accept": "application/json",

            "Content-Type": "application/json",

            "Authorization": (
                f"Bearer {api_key}"
            ),

            "Idempotency-Key": (
                cls._idempotency_key(
                    challenge_id
                )
            ),

        }

        # ---------------------------
        # Request payload
        # ---------------------------

        payload = {

            "from": sender_email,

            "from_name": sender_name,

            "to": [
                recipient,
            ],

            "subject": subject,

            "text": text_content,

            "html": html_content,

        }

        # ---------------------------
        # Prevent duplicate delivery
        # ---------------------------

        if not cls._reserve_delivery(
            challenge_id
        ):

            return

        # ---------------------------
        # Send through Yeslek Mail API
        # ---------------------------

        try:

            with requests.Session() as session:

                session.trust_env = False

                response = session.post(

                    endpoint,

                    headers=headers,

                    json=payload,

                    timeout=(3, timeout),

                    allow_redirects=False,

                    verify=True,

                )

        except requests.RequestException:

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            current_app.logger.warning(

                "Yeslek Mail OTP request failed"

            )

            raise YeslekMailDeliveryError(
                "OTP delivery unavailable"
            ) from None

        # ---------------------------
        # Validate HTTP response
        # ---------------------------

        if response.status_code != 202:

            cls._mark_delivery(

                challenge_id,

                (
                    "unknown"
                    if response.status_code >= 500
                    else "failed"
                ),

            )

            current_app.logger.warning(

                "Yeslek Mail OTP rejected: HTTP %s",

                response.status_code,

            )

            raise YeslekMailDeliveryError(
                "OTP delivery rejected"
            )

        # ---------------------------
        # Decode API response
        # ---------------------------

        try:

            result = response.json()

        except ValueError:

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            raise YeslekMailDeliveryError(
                "Invalid Yeslek Mail response"
            ) from None

        # ---------------------------
        # Validate message identifier
        # ---------------------------

        if (
            not isinstance(result, dict)
            or result.get("success") is not True
            or not isinstance(
                result.get("id"),
                str,
            )
        ):

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            raise YeslekMailDeliveryError(
                "Invalid Yeslek Mail message response"
            )

        try:

            message_id = uuid.UUID(
                result["id"]
            )

        except (
            ValueError,
            TypeError,
            AttributeError,
        ):

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            raise YeslekMailDeliveryError(
                "Invalid Yeslek Mail message identifier"
            ) from None

        # ---------------------------
        # Validate message status
        # ---------------------------

        message_status = result.get(
            "status"
        )

        if message_status not in (

            "queued",

            "sending",

            "sent",

            "delivered",

        ):

            cls._mark_delivery(

                challenge_id,

                "unknown",

            )

            raise YeslekMailDeliveryError(
                "OTP message was not accepted"
            )

        # ---------------------------
        # Mark API acceptance
        # ---------------------------

        cls._mark_delivery(

            challenge_id,

            "accepted",

        )

        # ---------------------------
        # Secure logging
        # ---------------------------

        current_app.logger.info(

            "Login OTP accepted by Yeslek Mail: %s",

            message_id,

        )