from __future__ import annotations

from datetime import timedelta

from celery import Celery

from sqlalchemy import delete

from extensions import db

from models.user import utc_now
from models.security_event import SecurityEvent

from repositories.session_repository import (
    SessionRepository,
)

from repositories.account_deletion_repository import (
    AccountDeletionRepository,
)


# ---------------------------
# Register privacy tasks
# ---------------------------

def register_privacy_tasks(celery_app: Celery) -> None:

    @celery_app.task(
        name="yeslek_mail.cleanup_privacy",
        ignore_result=True,
    )
    def cleanup_privacy():

        try:

            SessionRepository.cleanup()

            AccountDeletionRepository.expire_pending()

            db.session.execute(
                delete(SecurityEvent).where(
                    SecurityEvent.created_at
                    < utc_now() - timedelta(days=90)
                )
            )

            db.session.commit()

        except Exception:

            db.session.rollback()

            raise