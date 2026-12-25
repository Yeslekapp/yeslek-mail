from __future__ import annotations

import uuid

from typing import Any

from sqlalchemy import select, func, or_

from extensions import db

from models.contact import Contact
from models.contact_list_member import ContactListMember


# ---------------------------
# Contact repository
# ---------------------------

class ContactRepository:

    @staticmethod
    def list_by_user(
        user_id: uuid.UUID,
        search: str = "",
        status: str = "",
        page: int = 1,
        per_page: int = 25,
        list_id: uuid.UUID | None = None,
    ) -> tuple[list[Contact], int]:

        page = max(1, min(page, 1000))
        per_page = max(1, min(per_page, 100))

        filters = [Contact.user_id == user_id]

        if search:

            escaped = (
                search.replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
            )

            pattern = f"%{escaped}%"

            filters.append(
                or_(
                    Contact.email.ilike(pattern, escape="\\"),
                    Contact.first_name.ilike(pattern, escape="\\"),
                    Contact.last_name.ilike(pattern, escape="\\"),
                    Contact.phone.ilike(pattern, escape="\\"),
                )
            )

        if status:

            filters.append(Contact.consent_status == status)

        if list_id:

            filters.append(
                Contact.id.in_(
                    select(ContactListMember.contact_id).where(
                        ContactListMember.user_id == user_id,
                        ContactListMember.list_id == list_id,
                    )
                )
            )

        total = int(
            db.session.scalar(
                select(func.count(Contact.id)).where(*filters)
            ) or 0
        )

        statement = (
            select(Contact)
            .where(*filters)
            .order_by(Contact.created_at.desc(), Contact.id.desc())
            .offset((page - 1) * per_page)
            .limit(per_page)
        )

        return list(db.session.scalars(statement)), total

    @staticmethod
    def get_by_id(
        user_id: uuid.UUID,
        contact_id: uuid.UUID,
        for_update: bool = False,
    ) -> Contact | None:

        statement = select(Contact).where(
            Contact.user_id == user_id,
            Contact.id == contact_id,
        )

        if for_update:

            statement = statement.with_for_update()

        return db.session.scalar(statement)

    @staticmethod
    def get_by_email(
        user_id: uuid.UUID,
        email: str,
    ) -> Contact | None:

        return db.session.scalar(
            select(Contact).where(
                Contact.user_id == user_id,
                Contact.email == email,
            )
        )

    @staticmethod
    def count_by_user(user_id: uuid.UUID) -> int:

        return int(
            db.session.scalar(
                select(func.count(Contact.id)).where(
                    Contact.user_id == user_id
                )
            ) or 0
        )

    @staticmethod
    def statistics(user_id: uuid.UUID) -> dict[str, int]:

        result = {
            "unknown": 0,
            "subscribed": 0,
            "unsubscribed": 0,
        }

        rows = db.session.execute(
            select(
                Contact.consent_status,
                func.count(Contact.id),
            )
            .where(Contact.user_id == user_id)
            .group_by(Contact.consent_status)
        ).all()

        for status, count in rows:

            result[status] = int(count)

        result["total"] = sum(result.values())

        return result

    @staticmethod
    def create(**values: Any) -> Contact:

        contact = Contact(**values)

        db.session.add(contact)
        db.session.flush()

        return contact

    @staticmethod
    def delete(contact: Contact) -> None:

        db.session.delete(contact)
        db.session.flush()