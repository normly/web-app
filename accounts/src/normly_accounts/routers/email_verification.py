# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from normly_core.graph.domain import AccountTokenPurpose
from normly_core.graph.postgres.repositories import (
    PostgresAccountRepository,
    PostgresAccountTokenRepository,
)

from normly_accounts.credentials import end_other_sign_ins, reset_credentials
from normly_accounts.auth_limits import AuthRateLimiter, get_auth_limiter
from normly_accounts.dependencies import get_email_sender, get_session
from normly_core.notifications.email import EmailSender
from normly_core.notifications.mail import format_duration, render_email
from normly_accounts.routers.login import _create_session_response
from normly_accounts.schemas import SessionResponse, VerifyEmailRequest, VerifyEmailResendRequest
from normly_accounts.security import generate_token, verify_password

logger = logging.getLogger(__name__)

email_verification_router = APIRouter(prefix="/v1/accounts", tags=["email-verification"])

_VERIFICATION_TOKEN_LIFETIME = timedelta(hours=48)


def _public_base_url() -> str:
    return os.environ.get("NORMLY_PUBLIC_BASE_URL", "http://localhost:3000")


@email_verification_router.post("/verify-email", response_model=SessionResponse)
def verify_email(
    payload: VerifyEmailRequest, session: Session = Depends(get_session),
) -> SessionResponse:
    tokens = PostgresAccountTokenRepository(session)
    pending = tokens.find_unconsumed_token(payload.token, AccountTokenPurpose.EMAIL_VERIFICATION)
    if pending is None or pending.account_id is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    # Lock order (ADR-030): account row before token rows.
    account_repo = PostgresAccountRepository(session)
    account = account_repo.lock_account(pending.account_id)
    if account is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    if account.blocked_at is not None:
        raise HTTPException(status_code=403, detail="account_blocked")
    # The link proves the mailbox, not that its owner registered the account.
    # Only the password ties the two together; without it, the owner of a
    # mailbox someone else registered takes the password-reset path, which
    # removes the registrant's way in (REQ-SEC-005). Checked before the token
    # is consumed, so a mistyped password leaves the link usable.
    if account.password_hash is not None:
        if payload.password is None:
            raise HTTPException(status_code=401, detail="password_required")
        if not verify_password(payload.password, account.password_hash):
            raise HTTPException(status_code=401, detail="password_incorrect")
    if tokens.consume_token(payload.token, AccountTokenPurpose.EMAIL_VERIFICATION) is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")

    if account.email_verified_at is None:
        if account.password_hash is None:
            # A passwordless unverified account was created by a Google
            # identity that asserted this address without proving it. The
            # mailbox owner takes it over, as on a magic-link sign-in (ADR-030).
            reset_credentials(session, account.id)
        else:
            # Sessions from before the proof end; the response signs in anew.
            end_other_sign_ins(session, account.id)
        account_repo.mark_email_verified(account.id, datetime.now(timezone.utc))
    account = account_repo.get_account_by_id(account.id)
    return _create_session_response(account, session)


@email_verification_router.post("/verify-email/resend")
def resend_verification_email(
    payload: VerifyEmailResendRequest, session: Session = Depends(get_session),
    email_sender: EmailSender = Depends(get_email_sender),
    limiter: AuthRateLimiter = Depends(get_auth_limiter),
) -> dict:
    # Limits first: they commit (auth_limits). Counted for any address, as on
    # the reset request.
    limiter.check_mail_request()
    mail_allowed = limiter.may_mail(payload.email)
    account = PostgresAccountRepository(session).get_account_by_email(payload.email)
    if mail_allowed and account is not None and account.email_verified_at is None:
        now = datetime.now(timezone.utc)
        token = PostgresAccountTokenRepository(session).create_token(
            account_id=account.id, purpose=AccountTokenPurpose.EMAIL_VERIFICATION,
            token=generate_token(), created_at=now, expires_at=now + _VERIFICATION_TOKEN_LIFETIME,
        )
        mail = render_email(
            "verification", payload.locale, base_url=_public_base_url(),
            action_url=f"{_public_base_url()}/verify-email?token={token.token}",
            validity=format_duration(_VERIFICATION_TOKEN_LIFETIME, payload.locale),
        )
        try:
            email_sender.send(
                to=account.email, subject=mail.subject, body=mail.text, html=mail.html,
            )
        except Exception:
            # Same rationale as every other best-effort send in this
            # codebase (password_reset.py, registration.py, magic_link.py):
            # the request itself must not fail when SMTP is unreachable.
            # Log that a delivery failure happened, for on-call
            # observability, same as those other routers -- but never the
            # token itself.
            logger.exception("verify-email resend delivery failed for %s", account.email)
    session.commit()
    # Same response regardless of whether the account exists or is
    # already verified -- enumeration protection, same principle as
    # password-reset's own request endpoint.
    return {"status": "if_the_account_exists_and_is_unverified_an_email_was_sent"}
