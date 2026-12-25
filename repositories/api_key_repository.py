from __future__ import annotations

import uuid

from datetime import datetime, timezone

from sqlalchemy import select, func, or_

from extensions import db

from models.api_key import APIKey


# ---------------------------
# API key repository
# ---------------------------

class APIKeyRepository:

    # ---------------------------
    # List user keys
    # ---------------------------

    @staticmethod
    def list_by_user(
        user_id: uuid.UUID,
    ) -> list[APIKey]:

        statement = (

            select(APIKey)

            .where(APIKey.user_id == user_id)

            .order_by(APIKey.created_at.desc())

            .limit(100)

        )

        return list(
            db.session.scalars(statement).all()
        )

    # ---------------------------
    # Get owned key
    # ---------------------------

    @staticmethod
    def get_by_id(
        key_id: uuid.UUID,
        user_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> APIKey | None:

        statement = select(APIKey).where(

            APIKey.id == key_id,

            APIKey.user_id == user_id,

        )

        if for_update:

            statement = statement.with_for_update()

        return db.session.scalar(statement)

    # ---------------------------
    # Get key by hash
    # ---------------------------

    @staticmethod
    def get_by_hash(
        key_hash: str,
    ) -> APIKey | None:

        statement = select(APIKey).where(

            APIKey.key_hash == key_hash,

        )

        return db.session.scalar(statement)

    # ---------------------------
    # Count active keys
    # ---------------------------

    @staticmethod
    def count_active(
        user_id: uuid.UUID,
    ) -> int:

        now = datetime.now(timezone.utc)

        statement = select(
            func.count(APIKey.id)
        ).where(

            APIKey.user_id == user_id,

            APIKey.revoked_at.is_(None),

            or_(

                APIKey.expires_at.is_(None),

                APIKey.expires_at > now,

            ),

        )

        return int(
            db.session.scalar(statement) or 0
        )

    # ---------------------------
    # Create key
    # ---------------------------

    @staticmethod
    def create(
        *,
        user_id: uuid.UUID,
        name: str,
        key_prefix: str,
        key_hash: str,
        scope: str,
        expires_at: datetime,
    ) -> APIKey:

        api_key = APIKey(

            user_id=user_id,

            name=name,

            key_prefix=key_prefix,

            key_hash=key_hash,

            scope=scope,

            expires_at=expires_at,

        )

        db.session.add(api_key)

        db.session.flush()

        return api_key

    # ---------------------------
    # Revoke key
    # ---------------------------

    @staticmethod
    def revoke(api_key: APIKey) -> None:

        if api_key.revoked_at is None:

            api_key.revoked_at = datetime.now(
                timezone.utc
            )

            db.session.flush()