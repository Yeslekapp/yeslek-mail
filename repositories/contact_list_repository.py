from __future__ import annotations

import uuid

from sqlalchemy import select, func, delete
from sqlalchemy.dialects.postgresql import insert

from extensions import db

from models.contact_list import ContactList
from models.contact_list_member import ContactListMember


# ---------------------------
# Contact list repository
# ---------------------------

class ContactListRepository:

    @staticmethod
    def list_by_user(user_id: uuid.UUID):

        statement = (
            select(ContactList)
            .where(ContactList.user_id == user_id)
            .order_by(ContactList.name.asc())
            .limit(200)
        )

        return list(db.session.scalars(statement))

    @staticmethod
    def get_by_id(
        user_id: uuid.UUID,
        list_id: uuid.UUID,
        for_update: bool = False,
    ) -> ContactList | None:

        statement = select(ContactList).where(
            ContactList.user_id == user_id,
            ContactList.id == list_id,
        )

        if for_update:

            statement = statement.with_for_update()

        return db.session.scalar(statement)

    @staticmethod
    def count_by_user(user_id: uuid.UUID) -> int:

        return int(
            db.session.scalar(
                select(func.count(ContactList.id)).where(
                    ContactList.user_id == user_id
                )
            ) or 0
        )

    @staticmethod
    def count_members(
        user_id: uuid.UUID,
        list_id: uuid.UUID,
    ) -> int:

        return int(
            db.session.scalar(
                select(func.count(ContactListMember.contact_id))
                .where(
                    ContactListMember.user_id == user_id,
                    ContactListMember.list_id == list_id,
                )
            ) or 0
        )

    @staticmethod
    def get_contact_lists(
        user_id: uuid.UUID,
        contact_id: uuid.UUID,
    ):

        statement = (
            select(ContactList)
            .join(
                ContactListMember,
                ContactListMember.list_id == ContactList.id,
            )
            .where(
                ContactList.user_id == user_id,
                ContactListMember.user_id == user_id,
                ContactListMember.contact_id == contact_id,
            )
            .order_by(ContactList.name)
        )

        return list(db.session.scalars(statement))

    @staticmethod
    def add_member(
        user_id: uuid.UUID,
        contact_id: uuid.UUID,
        list_id: uuid.UUID,
    ) -> None:

        statement = (
            insert(ContactListMember)
            .values(
                user_id=user_id,
                contact_id=contact_id,
                list_id=list_id,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    "user_id",
                    "contact_id",
                    "list_id",
                ]
            )
        )

        db.session.execute(statement)

    @staticmethod
    def remove_member(
        user_id: uuid.UUID,
        contact_id: uuid.UUID,
        list_id: uuid.UUID,
    ) -> None:

        db.session.execute(
            delete(ContactListMember).where(
                ContactListMember.user_id == user_id,
                ContactListMember.contact_id == contact_id,
                ContactListMember.list_id == list_id,
            )
        )

    @staticmethod
    def create(**values) -> ContactList:

        item = ContactList(**values)

        db.session.add(item)
        db.session.flush()

        return item

    @staticmethod
    def delete(item: ContactList) -> None:

        db.session.delete(item)
        db.session.flush()