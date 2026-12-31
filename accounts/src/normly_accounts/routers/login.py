# accounts/src/normly_accounts/routers/login.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from normly_core.graph.domain import Account
from normly_core.graph.postgres.repositories import (
    PostgresAccountRepository,
    PostgresAccountSessionRepository,
)

from normly_accounts.auth_limits import AuthRateLimiter, get_auth_limiter
from normly_accounts.dependencies import get_session
from normly_accounts.schemas import AccountResponse, LoginRequest, LogoutRequest, \
    SessionResponse
from normly_accounts.security import generate_token, hash_password, verify_password

login_router = APIRouter(prefix="/v1/accounts", tags=["login"])

_SESSION_LIFETIME = timedelta(days=30)

# Checked against when there is no hash to check: an unknown address or an
# account without a password then costs the same bcrypt round as a wrong
# password, so the response time does not tell them apart (REQ-SEC-006).
_DUMMY_PASSWORD_HASH = hash_password("normly-login-timing-equaliser")


def avatar_data_url(account: Account) -> str | None:
    if account.avatar_image is None or account.avatar_content_type is None:
        return None
    encoded = base64.b64encode(account.avatar_image).decode("ascii")
    return f"data:{account.avatar_content_type};base64,{encoded}"


def _create_session_response(account: Account, session: Session) -> SessionResponse:
    # Every sign-in path ends here (password, magic link, Google, registration,
    # invitation), so this one check refuses a blocked account on all of them.
    if account.blocked_at is not None:
        raise HTTPException(status_code=403, detail="account_blocked")
    now = datetime.now(timezone.utc)
    session_repo = PostgresAccountSessionRepository(session)
    created = session_repo.create_session(
        account_id=account.id, session_token=generate_token(), created_at=now,
        expires_at=now + _SESSION_LIFETIME,
    )
    # Commit here, not just at the end of get_session()'s request scope.
    # FastAPI (routing.py's request_response wrapper) sends the HTTP
    # response and only THEN closes the yield-dependency's AsyncExitStack --
    # get_session()'s own `session.commit()` runs AFTER the client has
    # already received this response. A client that immediately calls
    # /v1/accounts/session with the token from this response races that
    # deferred commit: under READ COMMITTED, a second request's
    # get_session_by_token() can run (on its own connection) before this
    # session row is durable, and legitimately finds nothing -- a false 401
    # that looks like "logged out right after signing in". Confirmed by
    # direct measurement: a bare, non-concurrent, backend-only loop of
    # POST /v1/accounts/register immediately followed by GET
    # /v1/accounts/session (no browser, no proxy, no Next.js involved)
    # reproduced this in over half of 60 runs before this fix. Committing
    # explicitly here, before the response is even constructed, guarantees
    # the row is visible to any request that reacts to this response --
    # the later commit in get_session() becomes a harmless no-op.
    session.commit()
    return SessionResponse(
        session_token=created.session_token,
        account=AccountResponse(
            id=account.id, email=account.email,
            email_verified=account.email_verified_at is not None,
            first_name=account.first_name, last_name=account.last_name,
            has_avatar=account.avatar_image is not None,
            has_password=account.password_hash is not None,
            notification_preference=account.notification_preference.value,
            locale=account.locale or "de",
        ),
    )


@login_router.post("/login", response_model=SessionResponse)
def login(
    payload: LoginRequest, session: Session = Depends(get_session),
    limiter: AuthRateLimiter = Depends(get_auth_limiter),
) -> SessionResponse:
    # First, before any query of our own (the limiter commits), and before the
    # password check: a locked address is refused even with the right
    # password, or the lock would not stop guessing.
    attempt = limiter.begin_login(payload.email)
    account_repo = PostgresAccountRepository(session)
    account = account_repo.get_account_by_email(payload.email)

    # Same 401 whether the email is unknown or the password is wrong --
    # enumeration protection. A Google-only account (password_hash is None)
    # is checked against the dummy hash and always fails.
    stored_hash = account.password_hash if account is not None else None
    password_ok = verify_password(payload.password, stored_hash or _DUMMY_PASSWORD_HASH)
    if stored_hash is None or not password_ok:
        raise HTTPException(status_code=401, detail="invalid email or password")

    # An invitation accept may have reset this account since it was read
    # (ADR-030). Re-read it under a row lock, held until the session commits:
    # a hash that changed means the verified password no longer counts.
    locked = account_repo.lock_account(account.id)
    if locked is None or locked.password_hash != account.password_hash:
        raise HTTPException(status_code=401, detail="invalid email or password")

    attempt.succeeded()
    return _create_session_response(locked, session)


@login_router.post("/logout")
def logout(payload: LogoutRequest, session: Session = Depends(get_session)) -> dict:
    PostgresAccountSessionRepository(session).revoke_session(payload.session_token)
    session.commit()
    return {"status": "logged_out"}
