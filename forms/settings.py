from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    SelectField,
    BooleanField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    Regexp,
)

from services.settings_service import SettingsService


# ---------------------------
# Profile form
# ---------------------------

class ProfileForm(FlaskForm):

    full_name = StringField(
        validators=[
            DataRequired(),
            Length(max=120),
        ],
    )


# ---------------------------
# Preferences form
# ---------------------------

class PreferencesForm(FlaskForm):

    locale = SelectField(
        choices=[
            ("fr", "Français"),
            ("en", "English"),
        ],
        validators=[DataRequired()],
    )

    timezone = SelectField(
        choices=[
            (value, value)
            for value in SettingsService.TIMEZONES
        ],
        validators=[DataRequired()],
    )


# ---------------------------
# Notifications form
# ---------------------------

class NotificationsForm(FlaskForm):

    activity_notifications = BooleanField()

    marketing_notifications = BooleanField()


# ---------------------------
# Secure action form
# ---------------------------

class SettingsActionForm(FlaskForm):

    pass


# ---------------------------
# Deletion confirmation form
# ---------------------------

class DeletionConfirmForm(FlaskForm):

    code = StringField(
        validators=[
            DataRequired(),
            Length(min=6, max=6),
            Regexp(r"^[0-9]{6}$"),
        ],
    )