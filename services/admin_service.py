from __future__ import annotations

import uuid

from datetime import timedelta

from flask import abort

from models.user import User, utc_now

from repositories.admin_repository import (
    AdminRepository,
)

from repositories.admin_audit_repository import (
    AdminAuditRepository,
)

from repositories.session_repository import (
    SessionRepository,
)

from services.admin_audit_service import (
    AdminAuditService,
)

from services.quota_service import (
    QuotaService,
    QuotaError,
)
# ---------------------------
# Administrator service error
# ---------------------------

class AdminError(Exception):

    pass


# ---------------------------
# Administrator service
# ---------------------------

class AdminService:

    ROLES = (
        "user",
        "admin",
        "super_admin",
    )


    # ---------------------------
    # Quota management permission
    # ---------------------------

    @staticmethod
    def can_manage_quota(
        actor: User,
        target: User,
    ) -> bool:

        if not (

            actor.is_active

            and actor.is_email_verified

            and actor.is_super_admin

        ):

            return False

        if (
            target.is_super_admin
            and actor.id != target.id
        ):

            return False

        return True

    # ---------------------------
    # Update individual email quota
    # ---------------------------

    @classmethod
    def set_quota(
        cls,
        *,
        actor: User,
        user_id: uuid.UUID,
        daily_limit: int,
        monthly_limit: int,
    ) -> None:

        if not actor.is_super_admin:

            abort(403)

        target = AdminRepository.get_user(

            user_id,

            for_update=True,

        )

        if target is None:

            abort(404)

        if not cls.can_manage_quota(
            actor,
            target,
        ):

            abort(403)

        try:

            QuotaService.validate_limits(

                daily_limit,

                monthly_limit,

            )

        except QuotaError as exc:

            raise AdminError(
                str(exc)
            ) from None

        previous_daily, previous_monthly = (
            QuotaService.get_limits(
                target.id
            )
        )

        if (

            previous_daily == daily_limit

            and previous_monthly == monthly_limit

        ):

            return

        QuotaService.update_limits_locked(

            user_id=target.id,

            daily_limit=daily_limit,

            monthly_limit=monthly_limit,

        )

        AdminAuditService.record(

            actor_id=actor.id,

            target_id=target.id,

            action="quota_updated",

            before_value=(

                f"{previous_daily}/{previous_monthly}"

            ),

            after_value=(

                f"{daily_limit}/{monthly_limit}"

            ),

        )
    # ---------------------------
    # Dashboard
    # ---------------------------

    @staticmethod
    def get_dashboard() -> dict:

        now = utc_now()

        today = now.replace(
            hour=0,
            minute=0,
            second=0,
            microsecond=0,
        )

        month_start = today.replace(
            day=1
        )

        start = today - timedelta(
            days=6
        )

        end = today + timedelta(
            days=1
        )

        return {

            "metrics": (
                AdminRepository.dashboard_metrics(
                    month_start
                )
            ),

            "activity": (
                AdminRepository.activity(
                    start,
                    end,
                )
            ),

            "audit": (
                AdminAuditRepository.recent(
                    limit=20
                )
            ),

        }

    # ---------------------------
    # List users
    # ---------------------------

    @staticmethod
    def get_users(
        *,
        query: str,
        role: str,
        status: str,
        page: int,
    ) -> dict:

        page = max(
            1,
            min(page, 10000),
        )

        per_page = 25

        users, total = (
            AdminRepository.list_users(

                query=query.strip()[:120],

                role=role,

                status=status,

                page=page,

                per_page=per_page,

            )
        )

        return {

            "users": users,

            "quotas": QuotaService.snapshots(
                [user.id for user in users]
            ),

            "total": total,

            "page": page,

            "pages": max(

                1,

                (total + per_page - 1)
                // per_page,

            ),

        }

    # ---------------------------
    # User details
    # ---------------------------

    @staticmethod
    def get_user(
        user_id: uuid.UUID,
    ) -> dict:

        user = AdminRepository.get_user(
            user_id
        )

        if user is None:

            abort(404)

        return {

            "user": user,

            "quota": QuotaService.get_snapshot(
                user_id
            ),

            "resources": AdminRepository.user_resources(
                user_id
            ),

            "metrics": (
                AdminRepository.user_metrics(
                    user_id
                )
            ),

            "audit": (
                AdminAuditRepository.recent(
                    target_id=user_id,
                    limit=20,
                )
            ),

        }

    # ---------------------------
    # Administrator hierarchy
    # ---------------------------

    @staticmethod
    def can_manage(
        actor: User,
        target: User,
    ) -> bool:

        if not (

            actor.is_active

            and actor.is_email_verified

            and actor.is_admin

        ):

            return False

        if actor.id == target.id:

            return False

        if target.role == "super_admin":

            return False

        if actor.role == "admin":

            return target.role == "user"

        return actor.role == "super_admin"

    # ---------------------------
    # Change user account status
    # ---------------------------

    @classmethod
    def set_active(
        cls,
        *,
        actor: User,
        user_id: uuid.UUID,
        active: bool,
    ) -> None:

        target = AdminRepository.get_user(

            user_id,

            for_update=True,

        )

        if target is None:

            abort(404)

        if not cls.can_manage(
            actor,
            target,
        ):

            abort(403)

        if target.is_active == active:

            return

        previous = (

            "active"

            if target.is_active

            else "inactive"

        )

        target.is_active = active

        SessionRepository.revoke_all(
            target.id
        )

        AdminAuditService.record(

            actor_id=actor.id,

            target_id=target.id,

            action=(

                "user_activated"

                if active

                else "user_deactivated"

            ),

            before_value=previous,

            after_value=(

                "active"

                if active

                else "inactive"

            ),

        )

    # ---------------------------
    # Change administrator role
    # ---------------------------

    @classmethod
    def set_role(
        cls,
        *,
        actor: User,
        user_id: uuid.UUID,
        role: str,
    ) -> None:

        if not actor.is_super_admin:

            abort(403)

        if role not in (
            "user",
            "admin",
        ):

            raise AdminError(
                "invalid_role"
            )

        target = AdminRepository.get_user(

            user_id,

            for_update=True,

        )

        if target is None:

            abort(404)

        if not cls.can_manage(
            actor,
            target,
        ):

            abort(403)

        if target.role == role:

            return

        if role == "admin" and not (

            target.is_active

            and target.is_email_verified

        ):

            raise AdminError(
                "account_not_ready"
            )

        previous = target.role

        target.role = role

        # A new administrator must be
        # provisioned through the secure CLI.

        target.admin_totp_secret = None

        target.admin_totp_last_counter = None

        target.admin_mfa_failures = 0

        target.admin_mfa_window_at = None

        SessionRepository.revoke_all(
            target.id
        )

        AdminAuditService.record(

            actor_id=actor.id,

            target_id=target.id,

            action="role_changed",

            before_value=previous,

            after_value=role,

        )