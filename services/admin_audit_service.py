from __future__ import annotations

import uuid

from repositories.admin_audit_repository import (
    AdminAuditRepository,
)


# ---------------------------
# Administrator audit service
# ---------------------------

class AdminAuditService:

    ACTIONS = {

        "mfa_verified",

        "mfa_failed",

        "admin_logout",

        "user_activated",

        "user_deactivated",

        "role_changed",

        "admin_provisioned",
        "quota_updated",

    }

    @classmethod
    def record(
        cls,
        *,
        actor_id: uuid.UUID,
        action: str,
        target_id: uuid.UUID | None = None,
        before_value: str | None = None,
        after_value: str | None = None,
    ) -> None:

        if action not in cls.ACTIONS:

            raise ValueError(
                "invalid_admin_audit_action"
            )

        AdminAuditRepository.create(

            actor_id=actor_id,

            target_id=target_id,

            action=action,

            before_value=before_value,

            after_value=after_value,

        )