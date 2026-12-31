# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Test helpers around the Google sign-in flow (REQ-SEC-009)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from normly_core.graph.postgres.repositories import PostgresOAuthStateRepository

from normly_accounts.google_oauth import GoogleProfile
from normly_accounts.security import hash_oauth_binding

# The random value the BFF keeps in the starting browser's cookie.
BINDING = "browser-binding-" + "b" * 32


class FakeGoogleOAuthClient:
    """Records what the routes hand to Google; answers with a fixed profile."""

    def __init__(self, profile: GoogleProfile | None = None, error: Exception | None = None):
        self._profile = profile
        self._error = error
        self.exchanges: list[dict] = []

    def build_authorization_url(
        self, redirect_uri: str, state: str, code_challenge: str, nonce: str
    ) -> str:
        params = {"state": state, "code_challenge": code_challenge, "nonce": nonce}
        return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"

    def exchange_code(
        self, code: str, redirect_uri: str, code_verifier: str, nonce: str
    ) -> GoogleProfile:
        self.exchanges.append({"code": code, "code_verifier": code_verifier, "nonce": nonce})
        if self._error is not None:
            raise self._error
        assert self._profile is not None
        return self._profile


def override_google_client(app, profile: GoogleProfile | None = None, error=None):
    from normly_accounts.dependencies import get_google_oauth_client

    fake = FakeGoogleOAuthClient(profile, error)
    app.dependency_overrides[get_google_oauth_client] = lambda: fake
    return fake


def seed_state(
    db_session, state: str = "fake-state", *, binding: str = BINDING,
    code_verifier: str = "v" * 64, nonce: str = "fake-nonce",
) -> None:
    now = datetime.now(timezone.utc)
    PostgresOAuthStateRepository(db_session).create_state(
        state=state, binding_hash=hash_oauth_binding(binding),
        code_verifier=code_verifier, nonce=nonce,
        created_at=now, expires_at=now + timedelta(minutes=10),
    )
    db_session.commit()


def google_callback(client, params: dict, binding: str | None = BINDING):
    """The BFF's server-side call: callback parameters plus the cookie's binding."""
    body = dict(params)
    if binding is not None:
        body["binding"] = binding
    return client.post("/v1/accounts/google/callback", json=body)
