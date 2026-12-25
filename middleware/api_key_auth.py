from __future__ import annotations

from functools import wraps
from typing import Callable, Any

from flask import (
    current_app,
    request,
    jsonify,
    g,
)

from services.api_key_service import (
    APIKeyService,
    APIKeyError,
)


# ---------------------------
# API authentication errors
# ---------------------------

def _unauthorized():

    response = jsonify({

        "success": False,

        "error": "invalid_api_key",

    })

    response.status_code = 401

    response.headers["WWW-Authenticate"] = "Bearer"

    response.headers["Cache-Control"] = "no-store"

    return response


# ---------------------------
# API key authentication
# ---------------------------

def require_api_key(
    scope: str,
) -> Callable:

    if scope not in (
        "emails:send",
        "emails:read",
    ):

        raise ValueError("Invalid API scope")

    def decorator(
        function: Callable,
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

                return jsonify({

                    "success": False,

                    "error": "api_unavailable",

                }), 503

            authorization = request.headers.get(
                "Authorization",
                "",
            )

            if len(authorization) > 256:

                return _unauthorized()

            scheme, separator, secret = authorization.partition(
                " "
            )

            if (

                not separator

                or scheme.lower() != "bearer"

                or not secret

            ):

                return _unauthorized()

            try:

                identity = APIKeyService.authenticate(

                    secret=secret,

                    required_scope=scope,

                )

            except APIKeyError as exc:

                if str(exc) == "permission_denied":

                    return jsonify({

                        "success": False,

                        "error": "permission_denied",

                    }), 403

                if str(exc) == "operation_failed":

                    return jsonify({

                        "success": False,

                        "error": "api_unavailable",

                    }), 503

                return _unauthorized()

            # ---------------------------
            # Authenticated API identity
            # ---------------------------

            g.api_identity = identity

            g.api_user_id = identity.user_id

            g.api_key_id = identity.key_id

            return function(*args, **kwargs)

        return wrapper

    return decorator