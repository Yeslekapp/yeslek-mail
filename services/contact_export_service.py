from __future__ import annotations

import csv
import io

from sqlalchemy import select

from extensions import db

from models.contact import Contact

from services.contact_service import ContactService


# ---------------------------
# Contact CSV export
# ---------------------------

class ContactExportService:

    @staticmethod
    def safe_cell(value) -> str:

        text = str(value or "")

        if text.lstrip().startswith(
            ("=", "+", "-", "@")
        ) or text.startswith(("\t", "\r", "\n")):

            return "'" + text

        return text

    @classmethod
    def export_csv(cls, user_id) -> bytes:

        contacts = db.session.scalars(
            select(Contact)
            .where(Contact.user_id == user_id)
            .order_by(Contact.created_at.desc())
            .limit(ContactService.MAX_CONTACTS)
        )

        output = io.StringIO(newline="")

        writer = csv.writer(output)

        writer.writerow([
            "email",
            "first_name",
            "last_name",
            "phone",
            "consent_status",
            "consent_source",
        ])

        for contact in contacts:

            writer.writerow([
                cls.safe_cell(contact.email),
                cls.safe_cell(contact.first_name),
                cls.safe_cell(contact.last_name),
                cls.safe_cell(contact.phone),
                cls.safe_cell(contact.consent_status),
                cls.safe_cell(contact.consent_source),
            ])

        return output.getvalue().encode("utf-8-sig")