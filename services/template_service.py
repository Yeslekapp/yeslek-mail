from __future__ import annotations

import uuid

from datetime import datetime, timezone

from types import SimpleNamespace
from typing import Any

from flask import current_app

from sqlalchemy import select
from sqlalchemy.exc import (
    IntegrityError,
    SQLAlchemyError,
)

from extensions import db

from models.user import User
from models.email_template import EmailTemplate

from repositories.template_repository import (
    TemplateRepository,
)

from services.template_render_service import (
    TemplateRenderService,
    TemplateRenderError,
    RenderedTemplate,
)


# ---------------------------
# Template service error
# ---------------------------

class TemplateError(Exception):
    pass


# ---------------------------
# Template service
# ---------------------------

class TemplateService:

    MAX_TEMPLATES = 100

    MAX_BODY_BYTES = 500000

    # ---------------------------
    # Validate permissions
    # ---------------------------

    @staticmethod
    def _lock_user(
        user_id: uuid.UUID,
    ) -> User:

        if current_app.config.get(
            "PREVIEW_ONLY",
            False,
        ):

            raise TemplateError(
                "permission_denied"
            )

        user = db.session.scalar(
            select(User)
            .where(User.id == user_id)
            .with_for_update()
        )

        if (
            user is None
            or not user.is_active
            or not user.is_email_verified
        ):

            raise TemplateError(
                "permission_denied"
            )

        return user

    # ---------------------------
    # Validate template data
    # ---------------------------

    @classmethod
    def validate(
        cls,
        values: dict[str, Any],
    ) -> dict[str, Any]:

        name = values.get("name")

        description = values.get(
            "description",
            "",
        )

        subject = values.get("subject")

        body = values.get("body")

        body_format = values.get(
            "body_format",
            "html",
        )

        is_active = values.get(
            "is_active",
            True,
        )

        if (
            not isinstance(name, str)
            or not name.strip()
            or len(name.strip()) > 120
            or any(
                ord(char) < 32
                for char in name
            )
        ):

            raise TemplateError(
                "invalid_name"
            )

        if (
            not isinstance(description, str)
            or len(description) > 500
        ):

            raise TemplateError(
                "invalid_description"
            )

        if (
            not isinstance(subject, str)
            or not subject.strip()
            or len(subject) > 255
            or any(
                ord(char) < 32
                or ord(char) == 127
                for char in subject
            )
        ):

            raise TemplateError(
                "invalid_subject"
            )

        if body_format not in (
            "text",
            "html",
        ):

            raise TemplateError(
                "invalid_format"
            )

        if (
            not isinstance(body, str)
            or not body.strip()
        ):

            raise TemplateError(
                "invalid_body"
            )

        if (
            len(body.encode("utf-8"))
            > cls.MAX_BODY_BYTES
        ):

            raise TemplateError(
                "body_too_large"
            )

        if not isinstance(
            is_active,
            bool,
        ):

            raise TemplateError(
                "invalid_status"
            )

        try:

            variables = (
                TemplateRenderService.extract_variables(
                    subject,
                    body,
                )
            )

        except TemplateRenderError as error:

            raise TemplateError(
                str(error)
            ) from error

        return {
            "name": name.strip(),
            "description": (
                description.strip()
                or None
            ),
            "subject": subject.strip(),
            "body": body,
            "body_format": body_format,
            "variables": variables,
            "is_active": is_active,
        }

    # ---------------------------
    # List templates
    # ---------------------------

    @staticmethod
    def list_templates(
        user_id: uuid.UUID,
        search: str = "",
        page: int = 1,
        per_page: int = 25,
        active_only: bool = False,
    ):

        if len(search) > 120:

            raise TemplateError(
                "invalid_search"
            )

        return TemplateRepository.list_by_user(
            user_id=user_id,
            search=search.strip(),
            page=page,
            per_page=per_page,
            active_only=active_only,
        )

    # ---------------------------
    # Get template
    # ---------------------------

    @staticmethod
    def get_template(
        user_id: uuid.UUID,
        template_id: uuid.UUID,
    ) -> EmailTemplate:

        template = TemplateRepository.get_by_id(
            template_id=template_id,
            user_id=user_id,
        )

        if template is None:

            raise TemplateError(
                "template_not_found"
            )

        return template

    # ---------------------------
    # Create template
    # ---------------------------

    @classmethod
    def create_template(
        cls,
        user_id: uuid.UUID,
        values: dict[str, Any],
    ) -> EmailTemplate:

        validated = cls.validate(
            values
        )

        try:

            cls._lock_user(
                user_id
            )

            if (
                TemplateRepository.count_by_user(
                    user_id
                ) >= cls.MAX_TEMPLATES
            ):

                raise TemplateError(
                    "template_limit"
                )

            template = TemplateRepository.create(
                user_id=user_id,
                **validated,
            )

            db.session.commit()

            return template

        except TemplateError:

            db.session.rollback()

            raise

        except IntegrityError as error:

            db.session.rollback()

            raise TemplateError(
                "template_exists"
            ) from error

        except SQLAlchemyError as error:

            db.session.rollback()

            current_app.logger.error(
                "Template creation failed"
            )

            raise TemplateError(
                "operation_failed"
            ) from error

    # ---------------------------
    # Update template
    # ---------------------------

    @classmethod
    def update_template(
        cls,
        user_id: uuid.UUID,
        template_id: uuid.UUID,
        values: dict[str, Any],
    ) -> EmailTemplate:

        validated = cls.validate(
            values
        )

        try:

            cls._lock_user(
                user_id
            )

            template = TemplateRepository.get_by_id(
                template_id=template_id,
                user_id=user_id,
                for_update=True,
            )

            if template is None:

                raise TemplateError(
                    "template_not_found"
                )

            TemplateRepository.update(
                template,
                validated,
            )

            db.session.commit()

            return template

        except TemplateError:

            db.session.rollback()

            raise

        except IntegrityError as error:

            db.session.rollback()

            raise TemplateError(
                "template_exists"
            ) from error

        except SQLAlchemyError as error:

            db.session.rollback()

            raise TemplateError(
                "operation_failed"
            ) from error

    # ---------------------------
    # Duplicate template
    # ---------------------------

    @classmethod
    def duplicate_template(
        cls,
        user_id: uuid.UUID,
        template_id: uuid.UUID,
    ) -> EmailTemplate:

        try:

            cls._lock_user(
                user_id
            )

            template = TemplateRepository.get_by_id(
                template_id=template_id,
                user_id=user_id,
                for_update=True,
            )

            if template is None:

                raise TemplateError(
                    "template_not_found"
                )

            if (
                TemplateRepository.count_by_user(
                    user_id
                ) >= cls.MAX_TEMPLATES
            ):

                raise TemplateError(
                    "template_limit"
                )

            suffix = uuid.uuid4().hex[:8]

            duplicate = TemplateRepository.create(

                user_id=user_id,

                name=(
                    f"{template.name[:100]} - {suffix}"
                ),

                description=template.description,

                subject=template.subject,

                body_format=template.body_format,

                body=template.body,

                variables=list(
                    template.variables
                ),

                is_active=False,

            )

            db.session.commit()

            return duplicate

        except TemplateError:

            db.session.rollback()

            raise

        except SQLAlchemyError as error:

            db.session.rollback()

            raise TemplateError(
                "operation_failed"
            ) from error

    # ---------------------------
    # Delete template
    # ---------------------------

    @classmethod
    def delete_template(
        cls,
        user_id: uuid.UUID,
        template_id: uuid.UUID,
    ) -> None:

        try:

            cls._lock_user(
                user_id
            )

            template = TemplateRepository.get_by_id(
                template_id=template_id,
                user_id=user_id,
                for_update=True,
            )

            if template is not None:

                TemplateRepository.delete(
                    template
                )

            db.session.commit()

        except TemplateError:

            db.session.rollback()

            raise

        except SQLAlchemyError as error:

            db.session.rollback()

            raise TemplateError(
                "operation_failed"
            ) from error

    # ---------------------------
    # Render active template
    # ---------------------------

    @classmethod
    def render_template(
        cls,
        user_id: uuid.UUID,
        template_id: uuid.UUID,
        variables: dict[str, Any],
    ) -> RenderedTemplate:

        template = cls.get_template(
            user_id,
            template_id,
        )

        if not template.is_active:

            raise TemplateError(
                "template_inactive"
            )

        try:

            return TemplateRenderService.render(

                subject=template.subject,

                body=template.body,

                body_format=template.body_format,

                values=variables,

            )

        except TemplateRenderError as error:

            raise TemplateError(
                str(error)
            ) from error

    # ---------------------------
    # Preview templates
    # ---------------------------

    @staticmethod
    def get_preview_templates(
        translations: dict[str, Any],
    ) -> list[Any]:

        now = datetime.now(
            timezone.utc
        )

        templates = []

        for index, item in enumerate(
            translations["demo_templates"],
            start=1,
        ):

            templates.append(
                SimpleNamespace(

                    id=uuid.UUID(int=index),

                    name=item["name"],

                    description=item["description"],

                    subject=item["subject"],

                    body=item["body"],

                    body_format="html",

                    variables=(
                        TemplateRenderService.extract_variables(
                            item["subject"],
                            item["body"],
                        )
                    ),

                    is_active=True,

                    created_at=now,

                    updated_at=now,

                )
            )

        return templates