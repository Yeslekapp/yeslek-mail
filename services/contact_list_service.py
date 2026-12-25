from __future__ import annotations

import uuid

from types import SimpleNamespace

from repositories.contact_repository import ContactRepository

from repositories.contact_list_repository import (
    ContactListRepository,
)

from services.contact_service import (
    ContactService,
    ContactError,
    contact_transaction,
)


# ---------------------------
# Contact list service
# ---------------------------

class ContactListService:

    MAX_LISTS = 100

    @staticmethod
    def validate(values: dict) -> dict:

        name = ContactService.clean_text(
            values.get("name"),
            120,
        )

        if not name:

            raise ContactError("invalid_name")

        return {
            "name": name,
            "description": ContactService.clean_text(
                values.get("description"),
                500,
            ),
        }

    @staticmethod
    def get(user_id, list_id):

        item = ContactListRepository.get_by_id(
            user_id,
            list_id,
        )

        if item is None:

            raise ContactError("not_found")

        return item

    @classmethod
    def create(cls, user_id, values):

        data = cls.validate(values)

        with contact_transaction():

            ContactService.lock_user(user_id)

            if ContactListRepository.count_by_user(
                user_id
            ) >= cls.MAX_LISTS:

                raise ContactError("list_limit")

            item = ContactListRepository.create(
                user_id=user_id,
                **data,
            )

        return item

    @classmethod
    def update(cls, user_id, list_id, values):

        data = cls.validate(values)

        with contact_transaction():

            ContactService.lock_user(user_id)

            item = ContactListRepository.get_by_id(
                user_id,
                list_id,
                for_update=True,
            )

            if item is None:

                raise ContactError("not_found")

            for key, value in data.items():

                setattr(item, key, value)

        return item

    @staticmethod
    def delete(user_id, list_id):

        with contact_transaction():

            ContactService.lock_user(user_id)

            item = ContactListRepository.get_by_id(
                user_id,
                list_id,
                for_update=True,
            )

            if item is not None:

                ContactListRepository.delete(item)

    @staticmethod
    def set_membership(
        user_id,
        contact_id,
        list_id,
        enabled: bool,
    ):

        with contact_transaction():

            ContactService.lock_user(user_id)

            contact = ContactRepository.get_by_id(
                user_id,
                contact_id,
            )

            item = ContactListRepository.get_by_id(
                user_id,
                list_id,
            )

            if contact is None or item is None:

                raise ContactError("not_found")

            operation = (
                ContactListRepository.add_member
                if enabled
                else ContactListRepository.remove_member
            )

            operation(
                user_id,
                contact_id,
                list_id,
            )

    @staticmethod
    def preview_lists():

        return [
            SimpleNamespace(
                id=uuid.UUID(int=101),
                name="Yeslek",
                description="",
            ),
            SimpleNamespace(
                id=uuid.UUID(int=102),
                name="Newsletter",
                description="",
            ),
        ]