# accounts/src/normly_accounts/google_oauth.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import base64
import binascii
import hmac
import json
import os
import time
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlencode

import httpx

_AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
# Google documents both spellings as the ID token's issuer.
_ISSUERS = frozenset({"https://accounts.google.com", "accounts.google.com"})


@dataclass(frozen=True)
class GoogleProfile:
    subject_id: str
    email: str
    # Whether Google itself vouches for this address. A Google identity can
    # *assert* any email; only `email_verified` says Google checked it. The
    # callback needs the distinction before it links a Google subject to an
    # account that already exists.
    email_verified: bool


class IdTokenError(Exception):
    """The token response carries no ID token that belongs to this flow."""


class GoogleOAuthClient(Protocol):
    def build_authorization_url(
        self, redirect_uri: str, state: str, code_challenge: str, nonce: str
    ) -> str: ...

    def exchange_code(
        self, code: str, redirect_uri: str, code_verifier: str, nonce: str
    ) -> GoogleProfile: ...


def _decode_segment(segment: str) -> dict:
    padded = segment + "=" * (-len(segment) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(padded))
    except (binascii.Error, ValueError) as exc:
        raise IdTokenError("malformed ID token") from exc
    if not isinstance(claims, dict):
        raise IdTokenError("malformed ID token")
    return claims


def _verified_claims(id_token: object, client_id: str, nonce: str) -> dict:
    """
    Checks the ID token from Google's token response (OpenID Connect Core,
    3.1.3.7). Its signature is not checked: the token came straight from
    Google's token endpoint over TLS, authenticated with the client secret,
    which 3.1.3.7 accepts in place of a signature check. Issuer, audience,
    expiry and above all the nonce still have to match this very flow.
    """
    if not isinstance(id_token, str) or id_token.count(".") != 2:
        raise IdTokenError("no ID token")
    claims = _decode_segment(id_token.split(".")[1])
    if claims.get("iss") not in _ISSUERS:
        raise IdTokenError("unexpected issuer")
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if client_id not in audiences:
        raise IdTokenError("unexpected audience")
    if len(audiences) > 1 and claims.get("azp") != client_id:
        raise IdTokenError("unexpected authorized party")
    expires = claims.get("exp")
    if not isinstance(expires, (int, float)) or expires <= time.time():
        raise IdTokenError("expired ID token")
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(
        token_nonce.encode("utf-8"), nonce.encode("utf-8")
    ):
        raise IdTokenError("nonce mismatch")
    if not isinstance(claims.get("sub"), str) or not isinstance(claims.get("email"), str):
        raise IdTokenError("ID token without subject or email")
    return claims


class HttpxGoogleOAuthClient:
    """
    Real Google OpenID Connect Authorization Code flow client with PKCE
    (S256) and a nonce, implemented directly against Google's documented HTTP
    endpoints via httpx rather than a heavier official client library -- the
    flow is one token request, not enough surface to justify the extra
    dependency. The profile comes from the checked ID token.
    """

    def __init__(
        self, client_id: str, client_secret: str,
        transport: httpx.BaseTransport | None = None,
    ):
        self._client_id = client_id
        self._client_secret = client_secret
        self._transport = transport

    def build_authorization_url(
        self, redirect_uri: str, state: str, code_challenge: str, nonce: str
    ) -> str:
        params = {
            "client_id": self._client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "nonce": nonce,
        }
        return f"{_AUTHORIZATION_ENDPOINT}?{urlencode(params)}"

    def exchange_code(
        self, code: str, redirect_uri: str, code_verifier: str, nonce: str
    ) -> GoogleProfile:
        with httpx.Client(transport=self._transport) as http:
            token_response = http.post(
                _TOKEN_ENDPOINT,
                data={
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "code": code,
                    "code_verifier": code_verifier,
                    "redirect_uri": redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            token_response.raise_for_status()
            try:
                body = token_response.json()
            except ValueError as exc:
                raise IdTokenError("malformed token response") from exc

        id_token = body.get("id_token") if isinstance(body, dict) else None
        claims = _verified_claims(id_token, self._client_id, nonce)
        return GoogleProfile(
            subject_id=claims["sub"],
            email=claims["email"],
            # Fail closed: a token without the claim counts as unverified,
            # never as verified.
            email_verified=claims.get("email_verified") is True,
        )


def build_google_oauth_client_from_env() -> HttpxGoogleOAuthClient:
    return HttpxGoogleOAuthClient(
        client_id=os.environ.get("NORMLY_GOOGLE_CLIENT_ID", ""),
        client_secret=os.environ.get("NORMLY_GOOGLE_CLIENT_SECRET", ""),
    )
