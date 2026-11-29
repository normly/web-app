# accounts/src/normly_accounts/routers/password_reset.py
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
from normly_accounts.schemas import PasswordResetConfirmRequest, PasswordResetRequestRequest
from normly_accounts.security import generate_token, hash_password

logger = logging.getLogger(__name__)

password_reset_router = APIRouter(prefix="/v1/accounts/password-reset", tags=["password-reset"])

_RESET_TOKEN_LIFETIME = timedelta(hours=1)


def _public_base_url() -> str:
    return os.environ.get("NORMLY_PUBLIC_BASE_URL", "http://localhost:3000")


@password_reset_router.post("/request")
def request_password_reset(
    payload: PasswordResetRequestRequest, session: Session = Depends(get_session),
    email_sender: EmailSender = Depends(get_email_sender),
    limiter: AuthRateLimiter = Depends(get_auth_limiter),
) -> dict:
    # Limits first: they commit (auth_limits). The recipient's allowance is
    # counted for any address, known or not, so the cap does not reveal
    # which addresses have an account.
    limiter.check_mail_request()
    mail_allowed = limiter.may_mail(payload.email)
    account = PostgresAccountRepository(session).get_account_by_email(payload.email)
    if mail_allowed and account is not None and account.blocked_at is None:
        now = datetime.now(timezone.utc)
        token = PostgresAccountTokenRepository(session).create_token(
            account_id=account.id, purpose=AccountTokenPurpose.PASSWORD_RESET,
            token=generate_token(), created_at=now, expires_at=now + _RESET_TOKEN_LIFETIME,
        )
        mail = render_email(
            "password_reset", payload.locale, base_url=_public_base_url(),
            action_url=f"{_public_base_url()}/reset-password?token={token.token}",
            validity=format_duration(_RESET_TOKEN_LIFETIME, payload.locale),
        )
        try:
            email_sender.send(
                to=account.email, subject=mail.subject, body=mail.text, html=mail.html,
            )
        except Exception:
            # Per the design spec: the reset-request call itself must not
            # fail when SMTP is unreachable -- the token is already
            # persisted, delivery is decoupled (no retry mechanism yet,
            # tracked as an accepted open point). Failing loudly here would
            # also turn this into an account-enumeration side-channel: the
            # unknown-address branch below never calls send() at all, so a
            # raised exception here would make known vs. unknown addresses
            # distinguishable by status code during an SMTP outage. Never
            # log the token itself.
            logger.exception("password reset email delivery failed for %s", account.email)
    session.commit()
    # Same response whether or not the account exists -- enumeration
    # protection, same principle as login's generic 401.
    return {"status": "if_the_account_exists_an_email_was_sent"}


@password_reset_router.post("/confirm")
def confirm_password_reset(
    payload: PasswordResetConfirmRequest, session: Session = Depends(get_session),
) -> dict:
    tokens = PostgresAccountTokenRepository(session)
    pending = tokens.find_unconsumed_token(payload.token, AccountTokenPurpose.PASSWORD_RESET)
    if pending is None or pending.account_id is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    # Lock order (ADR-030): account row before token rows.
    account_repo = PostgresAccountRepository(session)
    account = account_repo.lock_account(pending.account_id)
    if account is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    if account.blocked_at is not None:
        # A link issued before the block must not set a password on a blocked
        # account; refused without consuming it, like the other sign-in paths.
        raise HTTPException(status_code=403, detail="account_blocked")
    if tokens.consume_token(payload.token, AccountTokenPurpose.PASSWORD_RESET) is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")

    if account.email_verified_at is None:
        # Following the link proves the mailbox only now. Whoever registered
        # the address before may not be its owner: their way in goes, as on a
        # magic-link sign-in (ADR-030), and the reset counts as verification.
        reset_credentials(session, account.id)
        account_repo.mark_email_verified(account.id, datetime.now(timezone.utc))
    else:
        # A reset is what someone does who fears another person holds the
        # account: every session ends, not just the others (REQ-SEC-005).
        end_other_sign_ins(session, account.id)
    account_repo.set_password_hash(account.id, hash_password(payload.new_password))
    session.commit()
    return {"status": "password_changed"}
