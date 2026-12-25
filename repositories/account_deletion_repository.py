from __future__ import annotations

import uuid

from sqlalchemy import select, update

from extensions import db
from models.user import utc_now

from models.account_deletion_request import (
    AccountDeletionRequest,
)


# ---------------------------
# Account deletion repository
# ---------------------------

class AccountDeletionRepository:

    @staticmethod
    def get(
        user_id: uuid.UUID,
        for_update: bool = False,
    ) -> AccountDeletionRequest | None:

        statement = select(AccountDeletionRequest).where(
            AccountDeletionRequest.user_id == user_id
        )

        if for_update:

            statement = statement.with_for_update()

        return db.session.execute(
            statement
        ).scalar_one_or_none()

    @staticmethod
    def expire_pending() -> int:

        result = db.session.execute(
            update(AccountDeletionRequest)
            .where(
                AccountDeletionRequest.status == "pending",
                AccountDeletionRequest.expires_at <= utc_now(),
            )
            .values(
                status="expired",
                code_hash=None,
            )
        )

        return int(result.rowcount or 0)