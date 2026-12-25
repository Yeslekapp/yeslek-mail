from __future__ import annotations

from flask_wtf import FlaskForm

from flask_wtf.file import MultipleFileField

from wtforms import (
    StringField,
    TextAreaField,
    HiddenField,
    SelectField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    Optional,
)


# ---------------------------
# Compose email form
# ---------------------------

class ComposeEmailForm(FlaskForm):

    sender_email = StringField(
        validators=[
            DataRequired(
                message="sender_required"
            ),
            Length(max=254),
        ]
    )

    sender_name = StringField(
        validators=[
            Optional(),
            Length(max=120),
        ]
    )

    recipients = TextAreaField(
        validators=[
            DataRequired(
                message="recipients_required"
            ),
            Length(max=6000),
        ]
    )

    cc = StringField(
        validators=[
            Optional(),
            Length(max=6000),
        ]
    )

    bcc = StringField(
        validators=[
            Optional(),
            Length(max=6000),
        ]
    )

    reply_to = StringField(
        validators=[
            Optional(),
            Length(max=254),
        ]
    )

    subject = StringField(
        validators=[
            DataRequired(
                message="invalid_subject"
            ),
            Length(
                max=255,
                message="invalid_subject",
            ),
        ]
    )

    body_format = SelectField(
        choices=[
            ("text", "text"),
            ("html", "html"),
        ],
        default="text",
        validators=[DataRequired()],
    )

    body = TextAreaField(
        validators=[
            DataRequired(
                message="message_required"
            ),
            Length(
                max=500000,
                message="message_too_large",
            ),
        ]
    )

    attachments = MultipleFileField()

    idempotency_key = HiddenField(
        validators=[
            DataRequired(),
            Length(min=16, max=128),
        ]
    )

    submit = SubmitField()