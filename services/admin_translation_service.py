from __future__ import annotations

import json

from functools import lru_cache

from pathlib import Path
from typing import Any

from flask import current_app, session


# ---------------------------
# Administrator translations
# ---------------------------

class AdminTranslationService:

    SUPPORTED_LOCALES = (
        "fr",
        "en",
    )

    @classmethod
    def get_locale(cls) -> str:

        locale = session.get(

            "lang",

            current_app.config.get(
                "DEFAULT_LANGUAGE",
                "fr",
            ),

        )

        if locale not in cls.SUPPORTED_LOCALES:

            return "fr"

        return locale

    @staticmethod
    @lru_cache(maxsize=8)
    def load(
        root_path: str,
        locale: str,
    ) -> dict[str, Any]:

        if locale not in ("fr", "en"):

            raise ValueError(
                "invalid_locale"
            )

        path = (

            Path(root_path)

            / "l10n"

            / f"admin{locale}.json"

        )

        with path.open(
            "r",
            encoding="utf-8-sig",
        ) as file:

            data = json.load(file)

        translations = data["admin"]

        if not isinstance(
            translations,
            dict,
        ):

            raise ValueError(
                "invalid_admin_translations"
            )

        return translations

    @classmethod
    def get(cls) -> tuple[str, dict[str, Any]]:

        locale = cls.get_locale()

        return (

            locale,

            cls.load(
                current_app.root_path,
                locale,
            ),

        )