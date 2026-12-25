from __future__ import annotations

from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    TextAreaField,
    SelectField,
    BooleanField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    Optional,
)


# ---------------------------
# Email template form
# ---------------------------

class EmailTemplateForm(FlaskForm):

    name = StringField(
        validators=[
            DataRequired(
                message="invalid_name"
            ),
            Length(
                max=120,
                message="invalid_name",
            ),
        ],
    )

    description = TextAreaField(
        validators=[
            Optional(),
            Length(
                max=500,
                message="invalid_description",
            ),
        ],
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
        ],
    )

    body_format = SelectField(
        choices=[
            ("html", "html"),
            ("text", "text"),
        ],
        default="html",
    )

    body = TextAreaField(
        validators=[
            DataRequired(
                message="invalid_body"
            ),
            Length(
                max=500000,
                message="body_too_large",
            ),
        ],
    )

    is_active = BooleanField(
        default=True,
    )

    submit = SubmitField()


# ---------------------------
# Template action form
# ---------------------------

class TemplateActionForm(FlaskForm):

    submit = SubmitField()


# ---------------------------
# Template preview form
# ---------------------------

class TemplatePreviewForm(FlaskForm):

    variables = TextAreaField(
        validators=[
            DataRequired(
                message="invalid_variables"
            ),
            Length(
                max=500000,
                message="invalid_variables",
            ),
        ],
    )

    submit = SubmitField()