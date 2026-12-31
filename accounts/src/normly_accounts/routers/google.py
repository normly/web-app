# accounts/src/normly_accounts/routers/google.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import os
import secrets
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from normly_core.graph.domain import canonical_email
from normly_core.graph.postgres.repositories import (
    GoogleIdentityAlreadyLinkedError,
    PostgresAccountGoogleIdentityRepository,
    PostgresAccountRepository,
    PostgresOAuthStateRepository,
)

from normly_accounts.credentials import reset_credentials
from normly_accounts.dependencies import get_google_oauth_client, get_session
from normly_accounts.google_oauth import GoogleOAuthClient, IdTokenError
from normly_accounts.routers.login import _create_session_response
from normly_accounts.schemas import (
    GoogleCallbackRequest,
    GoogleLoginRequest,
    GoogleLoginResponse,
    SessionResponse,
)
from normly_accounts.security import generate_token, hash_oauth_binding, pkce_challenge

google_router = APIRouter(prefix="/v1/accounts/google", tags=["google"])

_STATE_TTL = timedelta(minutes=10)
_STATE_RETENTION = timedelta(hours=1)


def _redirect_uri() -> str:
    # Google sends the browser back to the frontend's BFF route, never here:
    # this service is reached server-side only (frontend/README.md).
    return os.environ.get(
        "NORMLY_GOOGLE_REDIRECT_URI", "http://localhost:3000/api/auth/google/callback"
    )


@google_router.post("/login", response_model=GoogleLoginResponse)
def google_login(
    body: GoogleLoginRequest,
    session: Session = Depends(get_session),
    google_client: GoogleOAuthClient = Depends(get_google_oauth_client),
) -> GoogleLoginResponse:
    """
    Called server-side by the frontend's BFF, never by a browser: the BFF
    keeps `binding` in an HttpOnly cookie on its own origin and sends the
    browser on to the returned URL itself. Only that browser can then
    complete the callback (REQ-SEC-009). The state lives in the database
    because the BFF's server-side calls carry no browser cookies.
    """
    state = generate_token()
    # 64 random bytes give an 86-character verifier, within RFC 7636's 43-128.
    code_verifier = secrets.token_urlsafe(64)
    nonce = generate_token()
    now = datetime.now(timezone.utc)
    state_repo = PostgresOAuthStateRepository(session)
    state_repo.delete_states_before(now - _STATE_RETENTION)
    state_repo.create_state(
        state=state, binding_hash=hash_oauth_binding(body.binding),
        code_verifier=code_verifier, nonce=nonce,
        created_at=now, expires_at=now + _STATE_TTL,
    )
    session.commit()
    url = google_client.build_authorization_url(
        _redirect_uri(), state, pkce_challenge(code_verifier), nonce
    )
    return GoogleLoginResponse(authorization_url=url)


@google_router.post("/callback", response_model=SessionResponse)
def google_callback(
    body: GoogleCallbackRequest,
    session: Session = Depends(get_session),
    google_client: GoogleOAuthClient = Depends(get_google_oauth_client),
) -> SessionResponse:
    # The state counts only together with the binding of the browser that
    # started the flow, so the sign-in completes in that browser only
    # (REQ-SEC-009).
    stored = PostgresOAuthStateRepository(session).consume_state(
        body.state, hash_oauth_binding(body.binding)
    )
    if stored is None:
        raise HTTPException(status_code=400, detail="Google OAuth state mismatch")

    # Google's raw `error` value is never echoed back: it is third-party
    # input and tells the caller nothing they can act on.
    if body.error is not None or body.code is None:
        raise HTTPException(status_code=400, detail="Google OAuth was cancelled or failed")

    try:
        profile = google_client.exchange_code(
            body.code, _redirect_uri(), stored.code_verifier, stored.nonce
        )
    except (httpx.HTTPError, IdTokenError):
        # An expired/replayed code, a wrong PKCE verifier or a misconfigured
        # client secret makes Google answer non-2xx, which raise_for_status()
        # turns into an HTTPStatusError; transport failures raise other
        # HTTPError subclasses; an ID token with another nonce belongs to a
        # different flow. None is a bug in this service, so none is a 500.
        raise HTTPException(status_code=400, detail="Google OAuth token exchange failed")

    google_repo = PostgresAccountGoogleIdentityRepository(session)
    account_repo = PostgresAccountRepository(session)

    account = google_repo.get_account_by_google_subject(profile.subject_id)
    if account is None:
        # Not yet linked -- either a brand-new account, or an existing
        # email/password account with the same address to link to instead
        # of creating a duplicate.
        existing = account_repo.get_account_by_email(profile.email)
        if existing is not None:
            if existing.blocked_at is not None:
                # Refuse before linking: a blocked account gains no new sign-in path.
                raise HTTPException(status_code=403, detail="account_blocked")
            # Linking hands whoever completed this flow full control of an
            # account that already belongs to someone. A Google identity may
            # *assert* any address, so an unverified one is no evidence at
            # all -- refuse rather than take over the existing account.
            if not profile.email_verified:
                raise HTTPException(
                    status_code=400, detail="Google account email is not verified"
                )
            account = existing
            if existing.email_verified_at is None:
                # Google proves the mailbox of an account whose registrant
                # never did; that registrant may not be its owner. Their way
                # in goes before the link is made, as on a magic-link sign-in
                # (ADR-030, REQ-SEC-005). Lock order: account row first.
                locked_existing = account_repo.lock_account(existing.id)
                if locked_existing is not None and locked_existing.email_verified_at is None:
                    reset_credentials(session, existing.id)
        else:
            # No account to take over, so an unverified address is harmless
            # here: it can only create a new Google-only account reachable
            # by this very Google subject.
            account = account_repo.create_account(
                email=profile.email, password_hash=None, locale=body.locale
            )
        try:
            google_repo.link_google_identity(
                account_id=account.id, google_subject_id=profile.subject_id
            )
        except GoogleIdentityAlreadyLinkedError:
            # The account already carries a different Google identity -- e.g.
            # the user's original Google account was deleted and recreated,
            # giving them a new subject id for the same address. Resolving
            # that means unlinking the old identity, which needs a
            # deliberate, authenticated account-settings action rather than
            # a silent relink from an unauthenticated callback.
            raise HTTPException(
                status_code=409,
                detail="this account is already linked to a different Google identity",
            )

    # Same locked re-check as the password login: an invitation accept may
    # have reset this account since it was resolved (ADR-030). Under the row
    # lock, held until the session commits, the link this request used must
    # still exist; accept takes the same lock before removing it.
    locked = account_repo.lock_account(account.id)
    relinked = google_repo.get_account_by_google_subject(profile.subject_id)
    if locked is None or relinked is None or relinked.id != locked.id:
        raise HTTPException(status_code=401, detail="Google sign-in is no longer valid")
    account = locked

    # Google vouching for this very address proves the mailbox as well as our
    # own verification link would -- new, linked and returning accounts
    # alike. Only for the account's current address (it may have changed
    # since linking), and never for a blocked account, which
    # _create_session_response refuses below without any change to it.
    if (
        profile.email_verified
        and canonical_email(profile.email) == account.email
        and account.email_verified_at is None
        and account.blocked_at is None
    ):
        account_repo.mark_email_verified(account.id, datetime.now(timezone.utc))
        account = account_repo.get_account_by_id(account.id)

    return _create_session_response(account, session)
