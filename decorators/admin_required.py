from __future__ import annotations

import uuid

from functools import wraps
from typing import Any, Callable

from flask import (
    abort,
    current_app,
    g,
    redirect,
    request,
    url_for,
)

from flask_login import current_user

from sqlalchemy.exc import SQLAlchemyError

from extensions import db

from models.user import utc_now

from repositories.admin_repository import (
    AdminRepository,
)

from services.session_service import (
    SessionService,
)

from services.admin_mfa_service import (
    AdminMFAService,
    AdminMFAError,
)


# ---------------------------
# Administrator protection
# ---------------------------

def _protect(
    function: Callable,
    *,
    require_mfa: bool,
) -> Callable:

    @wraps(function)
    def wrapper(
        *args: Any,
        **kwargs: Any,
    ):

        if current_app.config.get(
            "PREVIEW_ONLY",
            False,
        ):

            abort(404)

        if not current_user.is_authenticated:

            return redirect(
                url_for("auth.login")
            )

        try:

            user_id = uuid.UUID(
                current_user.get_id()
            )

        except (
            ValueError,
            TypeError,
            AttributeError,
        ):

            abort(403)

        try:

            actor = AdminRepository.get_user(

                user_id,

                for_update=True,

            )

            if actor is None or not (

                actor.is_active

                and actor.is_email_verified

                and actor.is_admin

            ):

                abort(403)

            digest = SessionService.current_hash()

            if digest is None:

                abort(403)

            item = AdminRepository.lock_session(

                actor.id,

                digest,

            )

            if item is None:

                abort(403)

            if require_mfa:

                valid = (

                    bool(actor.admin_totp_secret)

                    and AdminMFAService.session_valid(
                        item
                    )

                )

                if not valid:

                    db.session.rollback()

                    if request.method in (
                        "GET",
                        "HEAD",
                    ):

                        return redirect(

                            url_for("admin.mfa")

                        )

                    abort(403)

                try:

                    AdminMFAService.cipher()

                except AdminMFAError:

                    abort(503)

                item.admin_last_activity_at = (
                    utc_now()
                )

            # ---------------------------
            # Authenticated admin identity
            # ---------------------------

            g.admin_actor = actor

            g.admin_session = item

            response = function(
                *args,
                **kwargs,
            )

            db.session.commit()

            return response

        except SQLAlchemyError:

            db.session.rollback()

            current_app.logger.error(
                "Administrator database operation failed"
            )

            abort(503)

        except Exception:

            db.session.rollback()

            raise

    return wrapper


# ---------------------------
# Require administrator role
# ---------------------------

def admin_role_required(
    function: Callable,
) -> Callable:

    return _protect(

        function,

        require_mfa=False,

    )


# ---------------------------
# Require verified administrator
# ---------------------------

def admin_required(
    function: Callable,
) -> Callable:

    return _protect(

        function,

        require_mfa=True,

    )