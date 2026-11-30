# accounts/src/normly_accounts/routers/registration.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from normly_core.graph.domain import AccountTokenPurpose
from normly_core.graph.postgres.repositories import (
    EmailAlreadyRegisteredError,
    PostgresAccountRepository,
    PostgresAccountTokenRepository,
)

from normly_accounts.auth_limits import AuthRateLimiter, get_auth_limiter
from normly_accounts.dependencies import get_email_sender, get_session
from normly_accounts.errors import PASSWORD_POLICY_RESPONSES
from normly_accounts.mail_delivery import send_after_response
from normly_core.notifications.email import EmailSender
from normly_core.notifications.mail import format_duration, render_email
from normly_accounts.schemas import RegisterRequest, RegisterResponse
from normly_accounts.security import generate_token, hash_password

registration_router = APIRouter(prefix="/v1/accounts", tags=["registration"])

_VERIFICATION_TOKEN_LIFETIME = timedelta(hours=48)


def _public_base_url() -> str:
    return os.environ.get("NORMLY_PUBLIC_BASE_URL", "http://localhost:3000")


@registration_router.post(
    "/register", response_model=RegisterResponse, responses=PASSWORD_POLICY_RESPONSES,
)
def register(
    payload: RegisterRequest, background_tasks: BackgroundTasks,
    session: Session = Depends(get_session),
    email_sender: EmailSender = Depends(get_email_sender),
    limiter: AuthRateLimiter = Depends(get_auth_limiter),
) -> RegisterResponse:
    # Limits first: they commit (auth_limits). The recipient's allowance is
    # counted for a new and an existing address alike.
    limiter.check_registration()
    mail_allowed = limiter.may_mail(payload.email)
    account_repo = PostgresAccountRepository(session)
    # Hashed before the address is looked at, so a new and an existing address
    # cost the same bcrypt round.
    password_hash = hash_password(payload.password)
    try:
        account = account_repo.create_account(
            email=payload.email, password_hash=password_hash, locale=payload.locale,
        )
    except EmailAlreadyRegisteredError:
        # Same answer as for a new address (REQ-SEC-006); only the owner of the
        # mailbox learns that the account exists.
        existing = account_repo.get_account_by_email(payload.email)
        if existing is not None and existing.blocked_at is None and mail_allowed:
            mail = render_email(
                "account_exists", payload.locale, base_url=_public_base_url(),
                action_url=f"{_public_base_url()}/login",
            )
            send_after_response(
                background_tasks, email_sender, to=existing.email, mail=mail, what="registration",
            )
        return RegisterResponse()

    if not mail_allowed:
        # The account stands; the owner can ask for the link again later.
        session.commit()
        return RegisterResponse()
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
    # Durable before the response, as on every path here: get_session's own
    # commit only runs after the client already has the answer.
    session.commit()
    send_after_response(
        background_tasks, email_sender, to=account.email, mail=mail, what="registration",
    )
    return RegisterResponse()
