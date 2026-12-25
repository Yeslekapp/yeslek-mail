from __future__ import annotations

import uuid
import re

from datetime import datetime, timezone
from types import SimpleNamespace
from contextlib import contextmanager
from typing import Any

from flask import current_app

from email_validator import (
    validate_email,
    EmailNotValidError,
)

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from extensions import db

from models.user import User

from repositories.contact_repository import ContactRepository


# ---------------------------
# Contact error
# ---------------------------

class ContactError(Exception):
    pass


# ---------------------------
# Contact transaction
# ---------------------------

@contextmanager
def contact_transaction():

    try:

        yield

        db.session.commit()

    except ContactError:

        db.session.rollback()
        raise

    except IntegrityError as error:

        db.session.rollback()

        raise ContactError("duplicate") from error

    except SQLAlchemyError as error:

        db.session.rollback()

        current_app.logger.error(
            "Contact database operation failed"
        )

        raise ContactError("operation_failed") from error


# ---------------------------
# Contact service
# ---------------------------

class ContactService:

    MAX_CONTACTS = 10000

    STATUSES = frozenset({
        "unknown",
        "subscribed",
        "unsubscribed",
    })

    @staticmethod
    def lock_user(user_id: uuid.UUID) -> User:

        if current_app.config.get("PREVIEW_ONLY"):

            raise ContactError("permission_denied")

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

            raise ContactError("permission_denied")

        return user

    @staticmethod
    def clean_text(
        value: Any,
        maximum: int,
    ) -> str | None:

        if value is None:

            return None

        if not isinstance(value, str):

            raise ContactError("invalid_field")

        value = value.strip()

        if (
            len(value) > maximum
            or any(ord(char) < 32 for char in value)
        ):

            raise ContactError("invalid_field")

        return value or None

    @classmethod
    def validate(cls, values: dict) -> dict:

        raw_email = values.get("email", "")

        if not isinstance(raw_email, str):

            raise ContactError("invalid_email")

        try:

            email = validate_email(
                raw_email.strip(),
                check_deliverability=False,
                allow_smtputf8=False,
            ).normalized.lower()

        except EmailNotValidError as error:

            raise ContactError("invalid_email") from error

        if len(email) > 254:

            raise ContactError("invalid_email")

        phone = cls.clean_text(
            values.get("phone"),
            32,
        )

        if phone and not re.fullmatch(
            r"[+0-9 ()-]{5,32}",
            phone,
        ):

            raise ContactError("invalid_phone")

        return {
            "email": email,
            "first_name": cls.clean_text(
                values.get("first_name"), 100
            ),
            "last_name": cls.clean_text(
                values.get("last_name"), 100
            ),
            "phone": phone,
        }

    @classmethod
    def consent_values(cls, values: dict) -> dict:

        status = values.get("consent_status", "unknown")

        if status not in cls.STATUSES:

            raise ContactError("invalid_status")

        source = cls.clean_text(
            values.get("consent_source"),
            255,
        )

        if status == "subscribed" and not source:

            raise ContactError("consent_required")

        return {
            "consent_status": status,
            "consent_source": source,
            "consent_updated_at": datetime.now(timezone.utc),
        }

    @staticmethod
    def get(user_id, contact_id):

        contact = ContactRepository.get_by_id(
            user_id,
            contact_id,
        )

        if contact is None:

            raise ContactError("not_found")

        return contact

    @classmethod
    def create(cls, user_id, values):

        data = cls.validate(values)
        consent = cls.consent_values(values)

        with contact_transaction():

            cls.lock_user(user_id)

            if ContactRepository.count_by_user(
                user_id
            ) >= cls.MAX_CONTACTS:

                raise ContactError("contact_limit")

            contact = ContactRepository.create(
                user_id=user_id,
                **data,
                **consent,
            )

        return contact

    @classmethod
    def update(cls, user_id, contact_id, values):

        data = cls.validate(values)
        consent = cls.consent_values(values)

        with contact_transaction():

            cls.lock_user(user_id)

            contact = ContactRepository.get_by_id(
                user_id,
                contact_id,
                for_update=True,
            )

            if contact is None:

                raise ContactError("not_found")

            if contact.email != data["email"]:

                consent = {
                    "consent_status": "unknown",
                    "consent_source": None,
                    "consent_updated_at": datetime.now(timezone.utc),
                }

            elif (
                contact.consent_status == consent["consent_status"]
                and contact.consent_source == consent["consent_source"]
            ):

                consent = {}

            for key, value in {**data, **consent}.items():

                setattr(contact, key, value)

        return contact

    @classmethod
    def delete(cls, user_id, contact_id):

        with contact_transaction():

            cls.lock_user(user_id)

            contact = ContactRepository.get_by_id(
                user_id,
                contact_id,
                for_update=True,
            )

            if contact is not None:

                ContactRepository.delete(contact)

    @staticmethod
    def preview_contacts():

        rows = [
            ("Ahmad", "Demo", "ahmad@example.com", "subscribed"),
            ("Sarah", "Demo", "sarah@example.com", "subscribed"),
            ("David", "Demo", "david@example.com", "unsubscribed"),
            ("Ali", "Demo", "ali@example.com", "unknown"),
        ]

        return [
            SimpleNamespace(
                id=uuid.UUID(int=index),
                first_name=first_name,
                last_name=last_name,
                full_name=f"{first_name} {last_name}",
                email=email,
                phone="",
                consent_status=status,
                consent_source="",
                created_at=datetime.now(timezone.utc),
            )
            for index, (first_name, last_name, email, status)
            in enumerate(rows, start=1)
        ]