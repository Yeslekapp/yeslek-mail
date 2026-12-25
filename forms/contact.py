from flask_wtf import FlaskForm

from flask_wtf.file import (
    FileField,
    FileRequired,
    FileAllowed,
)

from wtforms import (
    StringField,
    SelectField,
    HiddenField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    Optional,
)


# ---------------------------
# Contact form
# ---------------------------

class ContactForm(FlaskForm):

    email = StringField(
        validators=[
            DataRequired(),
            Length(max=254),
        ]
    )

    first_name = StringField(
        validators=[Optional(), Length(max=100)]
    )

    last_name = StringField(
        validators=[Optional(), Length(max=100)]
    )

    phone = StringField(
        validators=[Optional(), Length(max=32)]
    )

    consent_status = SelectField(
        choices=[
            ("unknown", "unknown"),
            ("subscribed", "subscribed"),
            ("unsubscribed", "unsubscribed"),
        ],
        default="unknown",
    )

    consent_source = StringField(
        validators=[Optional(), Length(max=255)]
    )

    submit = SubmitField()


# ---------------------------
# Contact action forms
# ---------------------------

class ContactActionForm(FlaskForm):

    submit = SubmitField()


class ContactMembershipForm(FlaskForm):

    list_id = HiddenField(
        validators=[DataRequired(), Length(max=36)]
    )

    operation = HiddenField(
        validators=[DataRequired(), Length(max=10)]
    )

    submit = SubmitField()


# ---------------------------
# Contact import form
# ---------------------------

class ContactImportForm(FlaskForm):

    file = FileField(
        validators=[
            FileRequired(),
            FileAllowed(["csv"]),
        ]
    )

    submit = SubmitField()