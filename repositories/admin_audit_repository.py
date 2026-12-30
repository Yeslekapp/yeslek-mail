from __future__ import annotations

import uuid

from datetime import datetime

from sqlalchemy import select, delete

from extensions import db

from models.admin_audit_log import AdminAuditLog


# ---------------------------
# Administrator audit repository
# ---------------------------

class AdminAuditRepository:

    @staticmethod
    def create(
        *,
        actor_id: uuid.UUID,
        action: str,
        target_id: uuid.UUID | None = None,
        before_value: str | None = None,
        after_value: str | None = None,
    ) -> AdminAuditLog:

        item = AdminAuditLog(

            actor_id=actor_id,

            target_id=target_id,

            action=action,

            before_value=before_value,

            after_value=after_value,

        )

        db.session.add(item)

        return item

    # ---------------------------
    # Recent audit events
    # ---------------------------

    @staticmethod
    def recent(
        *,
        target_id: uuid.UUID | None = None,
        limit: int = 20,
    ) -> list[AdminAuditLog]:

        statement = select(AdminAuditLog)

        if target_id is not None:

            statement = statement.where(

                AdminAuditLog.target_id == target_id

            )

        statement = (

            statement

            .order_by(
                AdminAuditLog.created_at.desc(),
                AdminAuditLog.id,
            )

            .limit(
                max(1, min(limit, 100))
            )

        )

        return list(
            db.session.scalars(statement).all()
        )

    # ---------------------------
    # Audit retention
    # ---------------------------

    @staticmethod
    def cleanup(
        before: datetime,
    ) -> int:

        result = db.session.execute(

            delete(AdminAuditLog).where(

                AdminAuditLog.created_at < before

            )

        )

        return int(
            result.rowcount or 0
        )