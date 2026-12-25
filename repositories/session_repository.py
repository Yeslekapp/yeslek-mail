from __future__ import annotations

import uuid

from sqlalchemy import select, update, delete

from extensions import db
from models.user import utc_now
from models.user_session import UserSession


# ---------------------------
# Session repository
# ---------------------------

class SessionRepository:

    @staticmethod
    def list_active(user_id: uuid.UUID) -> list[UserSession]:

        return list(
            db.session.scalars(
                select(UserSession)
                .where(
                    UserSession.user_id == user_id,
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > utc_now(),
                )
                .order_by(UserSession.created_at.desc())
            ).all()
        )

    @staticmethod
    def get_by_hash(
        user_id: uuid.UUID,
        token_hash: str,
    ) -> UserSession | None:

        return db.session.execute(
            select(UserSession).where(
                UserSession.user_id == user_id,
                UserSession.token_hash == token_hash,
                UserSession.revoked_at.is_(None),
                UserSession.expires_at > utc_now(),
            )
        ).scalar_one_or_none()

    @staticmethod
    def revoke(
        user_id: uuid.UUID,
        session_id: uuid.UUID,
    ) -> None:

        db.session.execute(
            update(UserSession)
            .where(
                UserSession.user_id == user_id,
                UserSession.id == session_id,
                UserSession.revoked_at.is_(None),
            )
            .values(revoked_at=utc_now())
        )

    @staticmethod
    def revoke_all(
        user_id: uuid.UUID,
        except_hash: str | None = None,
    ) -> None:

        statement = update(UserSession).where(
            UserSession.user_id == user_id,
            UserSession.revoked_at.is_(None),
        )

        if except_hash is not None:

            statement = statement.where(
                UserSession.token_hash != except_hash
            )

        db.session.execute(
            statement.values(revoked_at=utc_now())
        )

    @staticmethod
    def cleanup() -> int:

        result = db.session.execute(
            delete(UserSession).where(
                UserSession.expires_at <= utc_now()
            )
        )

        return int(result.rowcount or 0)