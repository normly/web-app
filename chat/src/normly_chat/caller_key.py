# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
The identity and quota keys of an anonymous caller. Same derivation as
api/'s rate limiter (api/src/normly_api/rate_limit.py): X-Normly-Anon-Id from
the frontend BFF plus the rightmost X-Forwarded-For entry, the one our own
reverse proxy appended (normly_core.client_address).

The anon id is a client cookie, so a second key per address alone bounds
what rotating it can gain (ADR-029). The same identity is passed on to api/
for the calls chat/ makes on the caller's behalf (see ApiClient.for_caller).
"""

from __future__ import annotations

from starlette.requests import Request

from normly_core.client_address import client_origin_address, limit_address, valid_anon_id


def _client_origin_address(request: Request) -> str:
    return client_origin_address(
        request.headers.get("x-forwarded-for"), request.client.host if request.client else None,
    )


def anonymous_caller(request: Request) -> tuple[str | None, str]:
    """(valid anon id or None, trusted origin address) of the caller."""
    return valid_anon_id(request.headers.get("x-normly-anon-id")), _client_origin_address(request)


def anonymous_caller_keys(request: Request) -> tuple[str, str]:
    """(caller key, address key) of an anonymous caller."""
    anon_id, origin = anonymous_caller(request)
    caller_key = f"anon:{anon_id}:{origin}" if anon_id else f"anon:{origin}"
    # The address key counts IPv6 per /64 prefix, or rotating within one
    # prefix would buy a fresh address quota each time.
    return caller_key, f"anon-address:{limit_address(origin)}"
