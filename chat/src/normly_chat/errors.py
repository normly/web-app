# chat/src/normly_chat/errors.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from normly_chat.api_client import ApiRateLimited
from normly_chat.budget_guard import BudgetExhausted
from normly_chat.schemas import ErrorResponse

COMMON_ERROR_RESPONSES: dict[int | str, dict[str, Any]] = {
    400: {
        "model": ErrorResponse,
        "description": "Malformed request -- an invalid or missing field.",
    },
    503: {
        "model": ErrorResponse,
        "description": "The service cannot reach the database, api/, accounts/, or the LLM endpoint.",
    },
}


def _describe_location(error: dict) -> str:
    location = error.get("loc") or ()
    return ".".join(str(part) for part in location) or "request"


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def _validation_error_as_400(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        locations = sorted({_describe_location(error) for error in exc.errors()})
        detail = "invalid or missing parameter: " + ", ".join(locations)
        return JSONResponse(status_code=400, content={"detail": detail})

    @app.exception_handler(BudgetExhausted)
    async def _budget_exhausted_as_429(request: Request, exc: BudgetExhausted) -> JSONResponse:
        seconds = math.ceil((exc.resets_at - datetime.now(timezone.utc)).total_seconds())
        return JSONResponse(
            status_code=429,
            content={"detail": {
                "reason": exc.reason,
                "resets_at": exc.resets_at.isoformat().replace("+00:00", "Z"),
                "anonymous": exc.anonymous,
            }},
            headers={"Retry-After": str(max(1, seconds))},
        )

    # api/ counts chat/'s lookups against the caller (ApiClient.for_caller),
    # so its refusal is the caller's own limit, not an outage. Registered for
    # the subclass, it wins over the httpx.HTTPError -> 503 handler below.
    @app.exception_handler(ApiRateLimited)
    async def _api_rate_limited_as_429(request: Request, exc: ApiRateLimited) -> JSONResponse:
        return JSONResponse(
            status_code=429, content={"detail": "rate_limited"},
            headers={"Retry-After": str(exc.retry_after)},
        )

    # Only genuinely infrastructure-level failures become 503. A programming
    # error (a KeyError, a None dereference) must NOT be dressed up as
    # "temporarily unavailable": that invites a pointless retry and hides the
    # defect from anyone watching status codes. Everything not listed here
    # propagates and surfaces as an honest 500.
    #
    # httpx.HTTPError is in the list here, unlike in api/'s otherwise identical
    # handler: chat/ is the one service that reaches out to siblings (api/,
    # accounts/, the LLM endpoint) over HTTP, so an unreachable or failing sibling is
    # this service's equivalent of the database going away -- the caller's
    # correct response is the same "retry me" signal.
    #
    # ConnectionError is a subclass of OSError and so is covered by it.
    for infrastructure_error in (SQLAlchemyError, OSError, httpx.HTTPError):

        @app.exception_handler(infrastructure_error)
        async def _infrastructure_error_as_503(
            request: Request, exc: Exception
        ) -> JSONResponse:
            return JSONResponse(
                status_code=503, content={"detail": "service temporarily unavailable"},
            )
