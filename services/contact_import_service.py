from __future__ import annotations

import csv
import io

from werkzeug.datastructures import FileStorage

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from extensions import db

from models.contact import Contact

from repositories.contact_repository import ContactRepository

from services.contact_service import (
    ContactService,
    ContactError,
    contact_transaction,
)


# ---------------------------
# Contact CSV import
# ---------------------------

class ContactImportService:

    MAX_FILE_SIZE = 2 * 1024 * 1024

    MAX_ROWS = 5000

    ALLOWED_COLUMNS = {
        "email",
        "first_name",
        "last_name",
        "phone",
    }

    @classmethod
    def import_csv(
        cls,
        user_id,
        file: FileStorage,
    ) -> dict[str, int]:

        if not file or not file.filename:

            raise ContactError("invalid_file")

        if not file.filename.lower().endswith(".csv"):

            raise ContactError("invalid_file")

        content = file.stream.read(
            cls.MAX_FILE_SIZE + 1
        )

        if len(content) > cls.MAX_FILE_SIZE:

            raise ContactError("file_too_large")

        try:

            text = content.decode("utf-8-sig")

            if "\x00" in text:

                raise ContactError("invalid_file")

            delimiter = (
                ";"
                if text.splitlines()[0].count(";")
                > text.splitlines()[0].count(",")
                else ","
            )

            reader = csv.DictReader(
                io.StringIO(text, newline=""),
                delimiter=delimiter,
                strict=True,
            )

            headers = reader.fieldnames or []

            if (
                "email" not in headers
                or len(headers) != len(set(headers))
                or not set(headers).issubset(cls.ALLOWED_COLUMNS)
            ):

                raise ContactError("invalid_columns")

            prepared = {}

            invalid = 0
            duplicates = 0

            for index, row in enumerate(reader, start=1):

                if index > cls.MAX_ROWS:

                    raise ContactError("import_limit")

                if None in row:

                    invalid += 1
                    continue

                try:

                    data = ContactService.validate(row)

                except ContactError:

                    invalid += 1
                    continue

                if data["email"] in prepared:

                    duplicates += 1
                    continue

                prepared[data["email"]] = data

        except (
            UnicodeDecodeError,
            csv.Error,
            IndexError,
        ) as error:

            raise ContactError("invalid_file") from error

        created = 0

        with contact_transaction():

            ContactService.lock_user(user_id)

            existing = set(
                db.session.scalars(
                    select(Contact.email).where(
                        Contact.user_id == user_id,
                        Contact.email.in_(list(prepared)),
                    )
                )
            )

            duplicates += len(existing)

            records = [
                {
                    "user_id": user_id,
                    **data,
                    "consent_status": "unknown",
                }
                for email, data in prepared.items()
                if email not in existing
            ]

            if (
                ContactRepository.count_by_user(user_id)
                + len(records)
                > ContactService.MAX_CONTACTS
            ):

                raise ContactError("contact_limit")

            for offset in range(0, len(records), 500):

                batch = records[offset:offset + 500]

                statement = (
                    insert(Contact)
                    .values(batch)
                    .on_conflict_do_nothing(
                        index_elements=["user_id", "email"]
                    )
                    .returning(Contact.id)
                )

                inserted = list(
                    db.session.scalars(statement)
                )

                created += len(inserted)

                duplicates += len(batch) - len(inserted)

        return {
            "created": created,
            "duplicates": duplicates,
            "invalid": invalid,
        }