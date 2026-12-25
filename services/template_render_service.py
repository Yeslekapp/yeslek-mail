from __future__ import annotations

import re

from html import escape
from typing import Any, Mapping

from dataclasses import dataclass


# ---------------------------
# Template rendering error
# ---------------------------

class TemplateRenderError(Exception):
    pass


# ---------------------------
# Rendered template
# ---------------------------

@dataclass(frozen=True, slots=True)
class RenderedTemplate:

    subject: str

    text_body: str | None

    html_body: str | None


# ---------------------------
# Safe template rendering
# ---------------------------

class TemplateRenderService:

    VARIABLE_PATTERN = re.compile(
        r"\{\{\s*([A-Za-z_][A-Za-z0-9_]{0,63})\s*\}\}"
    )

    MAX_VARIABLES = 50

    MAX_VALUE_LENGTH = 10000

    MAX_BODY_BYTES = 500000

    # ---------------------------
    # Extract variables
    # ---------------------------

    @classmethod
    def extract_variables(
        cls,
        *contents: str,
    ) -> list[str]:

        variables = set()

        for content in contents:

            if not isinstance(content, str):

                raise TemplateRenderError(
                    "invalid_body"
                )

            variables.update(
                cls.VARIABLE_PATTERN.findall(
                    content
                )
            )

            remaining = (
                cls.VARIABLE_PATTERN.sub(
                    "",
                    content,
                )
            )

            forbidden = (
                "{{",
                "}}",
                "{%",
                "%}",
                "{#",
                "#}",
            )

            if any(
                token in remaining
                for token in forbidden
            ):

                raise TemplateRenderError(
                    "invalid_variable_syntax"
                )

        if len(variables) > cls.MAX_VARIABLES:

            raise TemplateRenderError(
                "too_many_variables"
            )

        return sorted(
            variables
        )

    # ---------------------------
    # Validate variable values
    # ---------------------------

    @classmethod
    def validate_values(
        cls,
        required: list[str],
        values: Mapping[str, Any],
    ) -> dict[str, str]:

        if not isinstance(values, Mapping):

            raise TemplateRenderError(
                "invalid_variables"
            )

        if len(values) > cls.MAX_VARIABLES:

            raise TemplateRenderError(
                "too_many_variables"
            )

        if set(required) - set(values):

            raise TemplateRenderError(
                "missing_variables"
            )

        if set(values) - set(required):

            raise TemplateRenderError(
                "unknown_variables"
            )

        normalized = {}

        for key in required:

            value = values[key]

            if not isinstance(
                value,
                (str, int, float, bool),
            ):

                raise TemplateRenderError(
                    "invalid_variables"
                )

            value = str(value)

            if len(value) > cls.MAX_VALUE_LENGTH:

                raise TemplateRenderError(
                    "variable_too_long"
                )

            normalized[key] = value

        return normalized

    # ---------------------------
    # Substitute variables
    # ---------------------------

    @classmethod
    def _substitute(
        cls,
        content: str,
        values: dict[str, str],
        html_mode: bool = False,
    ) -> str:

        def replace(
            match: re.Match[str],
        ) -> str:

            value = values[
                match.group(1)
            ]

            if html_mode:

                return escape(
                    value,
                    quote=True,
                )

            return value

        return cls.VARIABLE_PATTERN.sub(
            replace,
            content,
        )

    # ---------------------------
    # Render template
    # ---------------------------

    @classmethod
    def render(
        cls,
        subject: str,
        body: str,
        body_format: str,
        values: Mapping[str, Any],
    ) -> RenderedTemplate:

        if body_format not in (
            "text",
            "html",
        ):

            raise TemplateRenderError(
                "invalid_format"
            )

        required = cls.extract_variables(
            subject,
            body,
        )

        normalized = cls.validate_values(
            required,
            values,
        )

        rendered_subject = cls._substitute(
            subject,
            normalized,
        )

        if (
            not rendered_subject.strip()
            or len(rendered_subject) > 255
            or any(
                ord(character) < 32
                or ord(character) == 127
                for character in rendered_subject
            )
        ):

            raise TemplateRenderError(
                "invalid_subject"
            )

        rendered_body = cls._substitute(
            body,
            normalized,
            html_mode=(
                body_format == "html"
            ),
        )

        if (
            len(
                rendered_body.encode("utf-8")
            ) > cls.MAX_BODY_BYTES
        ):

            raise TemplateRenderError(
                "body_too_large"
            )

        return RenderedTemplate(

            subject=rendered_subject,

            text_body=(
                rendered_body
                if body_format == "text"
                else None
            ),

            html_body=(
                rendered_body
                if body_format == "html"
                else None
            ),

        )