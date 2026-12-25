from flask_wtf import FlaskForm

from wtforms import (
    StringField,
    TextAreaField,
    SubmitField,
)

from wtforms.validators import (
    DataRequired,
    Length,
    Optional,
)


# ---------------------------
# Contact list form
# ---------------------------

class ContactListForm(FlaskForm):

    name = StringField(
        validators=[
            DataRequired(),
            Length(max=120),
        ]
    )

    description = TextAreaField(
        validators=[
            Optional(),
            Length(max=500),
        ]
    )

    submit = SubmitField()