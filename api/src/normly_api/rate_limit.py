# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from normly_core.client_address import client_origin_address, limit_address, valid_anon_id
from normly_core.graph.postgres.repositories import PostgresRateLimitRepository

# Anonymous requests/minute per key, applied to every api/ endpoint (not just
# search) -- see docs/superpowers/specs/2026-08-29-reference-graph-search-and-
# browse-design.md. Module-level so tests can monkeypatch it down to a small
# number instead of making hundreds of real requests. A fixed one-minute
# bucket (floored to the minute), not a sliding window: simple, and precise
# enough for the abuse pattern this guards against (systematic scraping),
# not split-second fairness.
#
# 300, not the 60 originally specified: one /documents/[id] page view alone
# costs 3+N requests (detail, edges, validity, plus one per edge to resolve
# its label), so ordinary browsing of a few documents would exhaust 60. This
# is a starting point chosen for headroom, not derived from measured traffic
# -- revisit once real usage patterns are known.
_REQUESTS_PER_WINDOW = 300

# The per-address ceiling, as a multiple of the per-caller limit. The anon id
# is a client cookie, so without it a fresh cookie per request would buy a
# fresh budget; the factor leaves room for several callers behind one address
# (NAT), like chat/'s address quota (ADR-029).
_ADDRESS_LIMIT_FACTOR = 3

# How long a spent bucket is kept. Comfortably longer than the one-minute
# window it belongs to, so nothing in use is ever removed, but short enough
# that the table stays small and the caller addresses embedded in its keys are
# not retained indefinitely. Enforced opportunistically on each request rather
# than by a scheduled job.
_BUCKET_RETENTION = timedelta(minutes=10)


def _client_origin_address(request: Request) -> str:
    # The rightmost X-Forwarded-For entry, the one our trusted proxy appended;
    # the direct peer when the header is absent (local/test requests). Shared
    # with chat/ and accounts/, see normly_core.client_address.
    return client_origin_address(
        request.headers.get("x-forwarded-for"), request.client.host if request.client else None,
    )


def enforce_rate_limit(request: Request) -> None:
    # X-Normly-Anon-Id is set by the frontend BFF's middleware and forwarded
    # on every proxied api/ call -- see frontend/src/middleware.ts -- and by
    # chat/ on the calls it makes for a caller. Its absence, or a value that
    # is no UUID, degrades to origin-address-only limiting rather than
    # rejecting the request.
    anon_id = valid_anon_id(request.headers.get("x-normly-anon-id"))
    origin = _client_origin_address(request)
    key = f"{anon_id}:{origin}" if anon_id else origin

    window_start = datetime.now(timezone.utc).replace(second=0, microsecond=0)

    # Deliberately NOT the request's own session (get_session): that session is
    # closed -- and therefore rolled back -- at the end of the request, and
    # repository methods in this codebase flush but never commit. Counting a
    # request must survive the request, including when the handler afterwards
    # raises: a 404 from a scanned document ID has to count against the caller's
    # quota, because ID scanning is exactly the abuse this guards against.
    engine = request.app.state.engine
    with Session(engine) as session:
        repository = PostgresRateLimitRepository(session)
        allowed = repository.record_and_check(
            key=key, window_start=window_start, limit=_REQUESTS_PER_WINDOW,
        )
        # Only requests the caller's own limit admits count against the
        # address, so one caller's refusals spare its neighbours. IPv6 counts
        # per /64 here, or rotating within one prefix would escape the cap.
        if allowed:
            allowed = repository.record_and_check(
                key=f"address:{limit_address(origin)}", window_start=window_start,
                limit=_REQUESTS_PER_WINDOW * _ADDRESS_LIMIT_FACTOR,
            )
        repository.delete_buckets_before(window_start - _BUCKET_RETENTION)
        session.commit()

    if not allowed:
        raise HTTPException(status_code=429, detail="rate limit exceeded")
