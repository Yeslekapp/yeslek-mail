from __future__ import annotations

from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    HiddenField,
    PasswordField,
    StringField,
    SubmitField,
)
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    Regexp,
)


# ---------------------------
# Login form
# ---------------------------

class LoginForm(FlaskForm):

    email = StringField(
        validators=[
            DataRequired(),
            Email(),
            Length(max=320),
        ],
    )

    password = PasswordField(
        validators=[
            DataRequired(),
            Length(min=1, max=128),
        ],
    )

    remember_me = BooleanField()

    submit = SubmitField()


# ---------------------------
# Register form
# ---------------------------

class RegisterForm(FlaskForm):

    full_name = StringField(
        validators=[
            DataRequired(),
            Length(min=2, max=120),
        ],
    )

    organization_name = StringField(
        validators=[
            DataRequired(),
            Length(min=2, max=160),
        ],
    )

    email = StringField(
        validators=[
            DataRequired(),
            Email(),
            Length(max=320),
        ],
    )

    password = PasswordField(
        validators=[
            DataRequired(),
            Length(min=12, max=128),
        ],
    )

    password_confirmation = PasswordField(
        validators=[
            DataRequired(),
            EqualTo("password"),
        ],
    )

    submit = SubmitField()


# ---------------------------
# Forgot password form
# ---------------------------

class ForgotPasswordForm(FlaskForm):

    email = StringField(
        validators=[
            DataRequired(
                message=(
                    "auth.password_reset.errors.email_required"
                ),
            ),
            Email(
                message=(
                    "auth.password_reset.errors.invalid_email"
                ),
            ),
            Length(
                max=320,
                message=(
                    "auth.password_reset.errors.invalid_email"
                ),
            ),
        ],
        render_kw={
            "autocomplete": "email",
            "inputmode": "email",
        },
    )

    submit = SubmitField()


# ---------------------------
# Reset password form
# ---------------------------

class ResetPasswordForm(FlaskForm):

    token = HiddenField(
        validators=[
            DataRequired(
                message=(
                    "auth.password_reset.errors.invalid_token"
                ),
            ),
            Regexp(
                r"\A[A-Za-z0-9_-]{43}\Z",
                message=(
                    "auth.password_reset.errors.invalid_token"
                ),
            ),
        ],
    )

    password = PasswordField(
        validators=[
            DataRequired(
                message=(
                    "auth.password_reset.errors.password_required"
                ),
            ),
            Length(
                min=12,
                max=128,
                message=(
                    "auth.password_reset.errors.invalid_password_length"
                ),
            ),
        ],
        render_kw={
            "autocomplete": "new-password",
            "maxlength": 128,
        },
    )

    password_confirmation = PasswordField(
        validators=[
            DataRequired(
                message=(
                    "auth.password_reset.errors.confirm_password_required"
                ),
            ),
            Length(
                max=128,
                message=(
                    "auth.password_reset.errors.invalid_password_length"
                ),
            ),
            EqualTo(
                "password",
                message=(
                    "auth.password_reset.errors.password_mismatch"
                ),
            ),
        ],
        render_kw={
            "autocomplete": "new-password",
            "maxlength": 128,
        },
    )

    submit = SubmitField()