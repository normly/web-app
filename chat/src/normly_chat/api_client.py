# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import uuid

import httpx


# api/ is a sibling service on the same network, not an LLM generation call:
# a request that has not answered in ten seconds is a failure worth surfacing
# as a 503, not something to keep waiting on. Set explicitly rather than
# inheriting httpx's implicit 5s default.
_TIMEOUT_SECONDS = 10.0


class ApiRateLimited(httpx.HTTPStatusError):
    """
    api/ refused a call because the caller's rate limit is spent. Still an
    httpx.HTTPError, so a lookup that may fail quietly (a citation label)
    keeps doing so; an answer that needs the lookup becomes a 429 for the
    caller (errors.py), not a 503.
    """

    def __init__(self, response: httpx.Response):
        super().__init__("api rate limit exceeded", request=response.request, response=response)
        try:
            self.retry_after = max(1, int(response.headers.get("retry-after", "")))
        except ValueError:
            self.retry_after = 60


def _raise_for_status(response: httpx.Response) -> None:
    if response.status_code == 429:
        raise ApiRateLimited(response)
    response.raise_for_status()


class ApiClient:
    """
    Thin httpx wrapper over api/'s public HTTP interface -- chat/ never
    imports api/'s routers or touches its database tables directly, exactly
    like an external third-party consumer of the same public API.
    """

    def __init__(self, base_url: str, caller_headers: dict[str, str] | None = None):
        self._base_url = base_url.rstrip("/")
        self._caller_headers = dict(caller_headers or {})

    def for_caller(self, *, anon_id: str | None, origin: str) -> ApiClient:
        """
        A client whose calls carry the end caller's identity, so api/'s rate
        limiter counts them against that caller instead of putting every chat
        user into one bucket keyed on this container's address.

        X-Forwarded-For is the single address chat/ itself trusts (the
        rightmost entry our proxy appended), never the caller-supplied rest
        of the chain. api/ is reachable only from inside the deployment, so
        only the BFF and chat/ can set these headers (AGENTS.md).
        """
        headers = {"X-Forwarded-For": origin}
        if anon_id is not None:
            headers["X-Normly-Anon-Id"] = anon_id
        return ApiClient(self._base_url, headers)

    def _http(self) -> httpx.Client:
        return httpx.Client(timeout=_TIMEOUT_SECONDS, headers=self._caller_headers)

    def search_document(
        self, issuer: str, designation: str, jurisdiction: str,
    ) -> dict | None:
        with self._http() as http:
            response = http.get(
                f"{self._base_url}/v1/documents",
                params={"issuer": issuer, "designation": designation, "jurisdiction": jurisdiction},
            )
        # 400: api/ refuses a designation it cannot look up (too long, a
        # control character; REQ-SEC-010) -- no such document, not an outage.
        if response.status_code in (400, 404):
            return None
        _raise_for_status(response)
        return response.json()

    def get_document(self, document_id: uuid.UUID, jurisdiction: str) -> dict | None:
        with self._http() as http:
            response = http.get(
                f"{self._base_url}/v1/documents/{document_id}",
                params={"jurisdiction": jurisdiction},
            )
        if response.status_code == 404:
            return None
        _raise_for_status(response)
        return response.json()

    def get_validity(self, document_id: uuid.UUID, jurisdiction: str) -> dict | None:
        with self._http() as http:
            response = http.get(
                f"{self._base_url}/v1/documents/{document_id}/validity",
                params={"jurisdiction": jurisdiction},
            )
        if response.status_code == 404:
            return None
        _raise_for_status(response)
        return response.json()

    def get_edges(self, document_id: uuid.UUID, jurisdiction: str) -> list[dict] | None:
        with self._http() as http:
            response = http.get(
                f"{self._base_url}/v1/documents/{document_id}/edges",
                params={"jurisdiction": jurisdiction},
            )
        if response.status_code == 404:
            return None
        _raise_for_status(response)
        return response.json()
