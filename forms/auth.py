from __future__ import annotations

import re

from email_validator import (
    validate_email,
    EmailNotValidError,
)

from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    ValidationError,
)


# ---------------------------
# Login form
# ---------------------------

class LoginForm(FlaskForm):

    email = StringField(

        validators=[

            DataRequired(
                message="email_required",
            ),

            Length(
                max=254,
                message="email_too_long",
            ),

        ],

    )

    submit = SubmitField()

    # ---------------------------
    # Validate email
    # ---------------------------

    def validate_email(
        self,
        field: StringField,
    ) -> None:

        email = (field.data or "").strip()

        try:

            result = validate_email(

                email,

                check_deliverability=False,

                allow_smtputf8=False,

            )

        except EmailNotValidError:

            raise ValidationError(
                "email_invalid"
            ) from None

        field.data = result.normalized


# ---------------------------
# OTP verification form
# ---------------------------

class OTPForm(FlaskForm):

    code = StringField(

        validators=[

            DataRequired(
                message="otp_required",
            ),

            Length(

                min=4,

                max=4,

                message="otp_invalid",

            ),

        ],

    )

    submit = SubmitField()

    # ---------------------------
    # Validate OTP code
    # ---------------------------

    def validate_code(
        self,
        field: StringField,
    ) -> None:

        code = field.data or ""

        if re.fullmatch(
            r"[0-9]{4}",
            code,
        ) is None:

            raise ValidationError(
                "otp_invalid"
            )


# ---------------------------
# Resend OTP form
# ---------------------------

class ResendOTPForm(FlaskForm):

    submit = SubmitField()