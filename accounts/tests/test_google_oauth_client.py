# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""The real Google client against a fake token endpoint (REQ-SEC-009)."""

import base64
import json
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from normly_accounts.google_oauth import (
    GoogleProfile,
    HttpxGoogleOAuthClient,
    IdTokenError,
)

CLIENT_ID = "client-id.apps.googleusercontent.com"
REDIRECT_URI = "https://app.example.org/api/auth/google/callback"


def _b64(data: dict) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()


def _id_token(**overrides) -> str:
    claims = {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "sub": "google-sub",
        "email": "person@example.de",
        "email_verified": True,
        "nonce": "the-nonce",
        "iat": int(time.time()),
        "exp": int(time.time()) + 300,
    }
    claims.update(overrides)
    claims = {key: value for key, value in claims.items() if value is not None}
    return f"{_b64({'alg': 'RS256'})}.{_b64(claims)}.signature"


def _client(id_token: str | None, requests: list[httpx.Request]) -> HttpxGoogleOAuthClient:
    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = {"access_token": "access", "token_type": "Bearer"}
        if id_token is not None:
            body["id_token"] = id_token
        return httpx.Response(200, json=body)

    return HttpxGoogleOAuthClient(
        CLIENT_ID, "secret", transport=httpx.MockTransport(handler)
    )


def test_the_authorization_url_carries_pkce_and_nonce():
    url = HttpxGoogleOAuthClient(CLIENT_ID, "secret").build_authorization_url(
        REDIRECT_URI, "the-state", "the-challenge", "the-nonce"
    )

    params = {key: values[0] for key, values in parse_qs(urlparse(url).query).items()}
    assert params["state"] == "the-state"
    assert params["code_challenge"] == "the-challenge"
    assert params["code_challenge_method"] == "S256"
    assert params["nonce"] == "the-nonce"
    assert params["scope"] == "openid email"


def test_the_code_exchange_sends_the_verifier_and_reads_the_id_token():
    requests: list[httpx.Request] = []

    profile = _client(_id_token(), requests).exchange_code(
        "the-code", REDIRECT_URI, "the-verifier", "the-nonce"
    )

    assert profile == GoogleProfile(
        subject_id="google-sub", email="person@example.de", email_verified=True
    )
    assert len(requests) == 1
    form = parse_qs(requests[0].content.decode())
    assert form["code_verifier"] == ["the-verifier"]
    assert form["code"] == ["the-code"]


def test_a_missing_email_verified_claim_counts_as_unverified():
    profile = _client(_id_token(email_verified=None), []).exchange_code(
        "c", REDIRECT_URI, "v", "the-nonce"
    )

    assert profile.email_verified is False


@pytest.mark.parametrize(
    "id_token",
    [
        pytest.param(_id_token(nonce="another-nonce"), id="wrong nonce"),
        pytest.param(_id_token(nonce=None), id="no nonce"),
        pytest.param(_id_token(aud="another-client"), id="wrong audience"),
        pytest.param(_id_token(iss="https://evil.example"), id="wrong issuer"),
        pytest.param(_id_token(exp=int(time.time()) - 10), id="expired"),
        pytest.param(_id_token(sub=None), id="no subject"),
        pytest.param("not-a-jwt", id="malformed"),
        pytest.param(None, id="no id token"),
    ],
)
def test_an_id_token_that_does_not_match_the_flow_is_refused(id_token):
    with pytest.raises(IdTokenError):
        _client(id_token, []).exchange_code("c", REDIRECT_URI, "v", "the-nonce")
