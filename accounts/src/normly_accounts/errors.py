# accounts/src/normly_accounts/errors.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from normly_accounts.password_policy import CODES as PASSWORD_POLICY_CODES
from normly_accounts.schemas import ErrorResponse

# Same arrangement as normly_api.errors: the handlers below are registered
# application-wide, so every route can answer with a 400 or a 503 regardless of
# what it declares itself. Passing this dict to include_router() is how that
# reaches the schema -- FastAPI merges the router-level `responses` with
# whatever a single route declares on top of them, and the route wins on a
# shared status code.
COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {
        "model": ErrorResponse,
        "description": "Malformed request -- an invalid or missing parameter or body field.",
    },
    503: {
        "model": ErrorResponse,
        "description": "The service cannot reach its database. Retrying may succeed.",
    },
}

# For the routes that set a password: the refusal under the password policy
# (REQ-SEC-007), declared per route on top of the shared responses above.
PASSWORD_POLICY_RESPONSES: dict[int | str, dict[str, Any]] = {
    422: {
        "model": ErrorResponse,
        "description": (
            "The new password breaks the password policy. `detail` is one of "
            "password_too_short, password_too_long, password_too_common, "
            "password_matches_email."
        ),
    },
}


def _describe_location(error: dict) -> str:
    """
    Name WHERE a validation error occurred, using only the location path
    pydantic reports ("body", "email") -> "body.email".

    The submitted value is deliberately never echoed back: reflecting caller
    input into a response body is an avoidable detail-leak, and here it would
    mean echoing passwords and tokens.
    """
    location = error.get("loc") or ()
    return ".".join(str(part) for part in location) or "request"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation_error_as_400(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # A missing query parameter and a malformed request body both land
        # here, so the message is built from the reported locations rather
        # than assuming either one.
        errors = exc.errors()
        policy_codes = [error["type"] for error in errors if error["type"] in PASSWORD_POLICY_CODES]
        if policy_codes and len(policy_codes) == len(errors):
            # The request is well-formed; only the chosen password is refused,
            # with a code the frontend can explain (REQ-SEC-007).
            return JSONResponse(status_code=422, content={"detail": policy_codes[0]})
        locations = sorted({_describe_location(error) for error in errors})
        detail = "invalid or missing parameter: " + ", ".join(locations)
        return JSONResponse(status_code=400, content={"detail": detail})

    # Only genuinely infrastructure-level failures become 503. A programming
    # error (a KeyError, a None dereference, a RuntimeError raised on an
    # inconsistent database state) must NOT be dressed up as "temporarily
    # unavailable": that invites a pointless retry and hides the defect from
    # anyone watching status codes. Everything not listed here propagates and
    # surfaces as an honest 500.
    #
    # ConnectionError is a subclass of OSError and so is covered by it.
    for infrastructure_error in (SQLAlchemyError, OSError):

        @app.exception_handler(infrastructure_error)
        async def _infrastructure_error_as_503(
            request: Request, exc: Exception
        ) -> JSONResponse:
            return JSONResponse(
                status_code=503,
                content={"detail": "service temporarily unavailable"},
            )
