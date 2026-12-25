from wtforms import (
    Form,
    SelectField,
    DateField,
)

from wtforms.validators import Optional


# ---------------------------
# Statistics filter form
# ---------------------------

class StatisticsFilterForm(Form):

    period = SelectField(
        choices=[
            ("today", "today"),
            ("7days", "7days"),
            ("30days", "30days"),
            ("90days", "90days"),
            ("year", "year"),
            ("custom", "custom"),
        ],
        default="30days",
    )

    start = DateField(
        format="%Y-%m-%d",
        validators=[Optional()],
    )

    end = DateField(
        format="%Y-%m-%d",
        validators=[Optional()],
    )