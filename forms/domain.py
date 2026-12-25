from __future__ import annotations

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

from services.domain_service import (
    DomainService,
    DomainError,
)


# ---------------------------
# Create domain form
# ---------------------------

class DomainForm(FlaskForm):

    name = StringField(

        validators=[

            DataRequired(
                message="domain_required",
            ),

            Length(
                max=253,
                message="invalid_domain",
            ),

        ],

    )

    submit = SubmitField()

    # ---------------------------
    # Validate domain name
    # ---------------------------

    def validate_name(
        self,
        field: StringField,
    ) -> None:

        try:

            field.data = DomainService.normalize_name(
                field.data or ""
            )

        except DomainError as exc:

            raise ValidationError(
                str(exc)
            ) from None


# ---------------------------
# Verify domain form
# ---------------------------

class VerifyDomainForm(FlaskForm):

    submit = SubmitField()


# ---------------------------
# Delete domain form
# ---------------------------

class DeleteDomainForm(FlaskForm):

    submit = SubmitField()