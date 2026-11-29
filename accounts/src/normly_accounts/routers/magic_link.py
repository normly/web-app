# accounts/src/normly_accounts/routers/magic_link.py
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

from normly_accounts.credentials import reset_credentials
from normly_accounts.auth_limits import AuthRateLimiter, get_auth_limiter
from normly_accounts.dependencies import get_email_sender, get_session
from normly_core.notifications.email import EmailSender
from normly_core.notifications.mail import format_duration, render_email
from normly_accounts.routers.login import _create_session_response
from normly_accounts.schemas import MagicLinkConfirmRequest, MagicLinkRequestRequest, \
    SessionResponse
from normly_accounts.security import generate_token

logger = logging.getLogger(__name__)

magic_link_router = APIRouter(prefix="/v1/accounts/magic-link", tags=["magic-link"])

_MAGIC_LINK_TOKEN_LIFETIME = timedelta(minutes=15)


def _public_base_url() -> str:
    return os.environ.get("NORMLY_PUBLIC_BASE_URL", "http://localhost:3000")


@magic_link_router.post("/request")
def request_magic_link(
    payload: MagicLinkRequestRequest, session: Session = Depends(get_session),
    email_sender: EmailSender = Depends(get_email_sender),
    limiter: AuthRateLimiter = Depends(get_auth_limiter),
) -> dict:
    # Limits first: they commit (auth_limits). Counted for any address, as on
    # the reset request; beyond the cap the same neutral answer, without
    # token or mail.
    limiter.check_mail_request()
    if not limiter.may_mail(payload.email):
        return {"status": "if_the_request_is_valid_an_email_was_sent"}
    account = PostgresAccountRepository(session).get_account_by_email(payload.email)
    if account is not None and account.blocked_at is not None:
        # Same neutral answer as for any address: no token, no mail.
        return {"status": "if_the_request_is_valid_an_email_was_sent"}

    token_repo = PostgresAccountTokenRepository(session)
    now = datetime.now(timezone.utc)
    expires_at = now + _MAGIC_LINK_TOKEN_LIFETIME
    if account is not None:
        token = token_repo.create_token(
            account_id=account.id, purpose=AccountTokenPurpose.MAGIC_LINK,
            token=generate_token(), created_at=now, expires_at=expires_at,
        )
    else:
        # Magic-link is a login AND a registration path, but for an address we
        # have never seen the token names the address rather than an account:
        # the account is created at `confirm`, once the link has been followed
        # and the mailbox is thereby proven readable. Creating it here would
        # let anyone conjure a permanent account for any address they can
        # type, unauthenticated.
        token = token_repo.create_token(
            email=payload.email, purpose=AccountTokenPurpose.MAGIC_LINK,
            token=generate_token(), created_at=now, expires_at=expires_at,
        )
    mail = render_email(
        "magic_link", payload.locale, base_url=_public_base_url(),
        action_url=f"{_public_base_url()}/magic-link?token={token.token}",
        validity=format_duration(_MAGIC_LINK_TOKEN_LIFETIME, payload.locale),
    )
    try:
        email_sender.send(
            to=payload.email, subject=mail.subject, body=mail.text, html=mail.html,
        )
    except Exception:
        # Per the design spec: the magic-link request itself must not fail
        # when SMTP is unreachable -- the token is already persisted, delivery
        # is decoupled (no retry mechanism yet, tracked as an accepted open
        # point). Never log the token itself.
        logger.exception("magic link email delivery failed for %s", payload.email)
    session.commit()
    return {"status": "if_the_request_is_valid_an_email_was_sent"}


@magic_link_router.post("/confirm", response_model=SessionResponse)
def confirm_magic_link(
    payload: MagicLinkConfirmRequest, session: Session = Depends(get_session),
) -> SessionResponse:
    tokens = PostgresAccountTokenRepository(session)
    account_repo = PostgresAccountRepository(session)

    pending = tokens.find_unconsumed_token(payload.token, AccountTokenPurpose.MAGIC_LINK)
    if pending is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    # A token naming a bare address may find its account created in the
    # meantime (a registration or a Google login could have claimed the
    # address between the request and this confirm).
    existing = (
        account_repo.get_account_by_id(pending.account_id)
        if pending.account_id is not None
        else account_repo.get_account_by_email(pending.email)
    )
    if existing is not None:
        # Lock order (ADR-030): account row before token rows. The re-read
        # also sees the latest committed state, as on password login.
        existing = account_repo.lock_account(existing.id)

    consumed = tokens.consume_token(payload.token, AccountTokenPurpose.MAGIC_LINK)
    if consumed is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")

    account = existing
    if account is None:
        # The token named a bare address, and following the link has just
        # proven the mailbox readable -- so this, not the request, is where
        # the account comes into being.
        assert consumed.email is not None  # ck_account_token_account_or_email
        account = account_repo.create_account(
            email=consumed.email, password_hash=None, locale=payload.locale,
        )
    elif account.email_verified_at is None and account.blocked_at is None:
        # The mailbox is proven only now. Whoever registered the address
        # before may not be its owner: their way in goes, the content stays
        # (ADR-030). A blocked account is refused below without changes.
        reset_credentials(session, account.id)

    if account.email_verified_at is None and account.blocked_at is None:
        # Completing a magic-link login proves control of the mailbox --
        # the same proof email verification exists to establish. No
        # separate verification step needed for a magic-link-created or
        # magic-link-confirmed account.
        account_repo.mark_email_verified(account.id, datetime.now(timezone.utc))
    account = account_repo.get_account_by_id(account.id)

    return _create_session_response(account, session)
