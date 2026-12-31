# accounts/src/normly_accounts/routers/email_change.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from normly_core.graph.domain import (
    Account, AccountTokenPurpose, EmailAlreadyRegisteredError, Role,
)
from normly_core.graph.postgres.repositories import (
    PostgresAccountRepository,
    PostgresAccountSessionRepository,
    PostgresAccountTokenRepository,
)

from normly_accounts.credentials import (
    end_other_sign_ins, require_recent_sign_in, reset_credentials,
)
from normly_accounts.dependencies import (
    CurrentAuth, get_current_auth, get_email_sender, get_session,
)
from normly_core.notifications.email import EmailSender
from normly_core.notifications.mail import format_duration, render_email
from normly_accounts.schemas import EmailChangeRequest, EmailConfirmRequest, EmailRevertRequest
from normly_accounts.security import generate_token, verify_password

logger = logging.getLogger(__name__)

email_change_router = APIRouter(prefix="/v1/accounts/email", tags=["email-change"])

_EMAIL_CHANGE_TOKEN_LIFETIME = timedelta(hours=24)
_EMAIL_REVERT_TOKEN_LIFETIME = timedelta(days=7)
_BEARER_PREFIX = "Bearer "


def _public_base_url() -> str:
    return os.environ.get("NORMLY_PUBLIC_BASE_URL", "http://localhost:3000")


@email_change_router.post("/change")
def request_email_change(
    payload: EmailChangeRequest, auth: CurrentAuth = Depends(get_current_auth),
    session: Session = Depends(get_session), email_sender: EmailSender = Depends(get_email_sender),
) -> dict:
    account = auth.account
    # A session alone does not move the account (REQ-SEC-005): whoever holds
    # one could otherwise take the account over through a mailbox of theirs.
    if account.password_hash is not None:
        if payload.current_password is None or not verify_password(
            payload.current_password, account.password_hash
        ):
            raise HTTPException(status_code=401, detail="current password is incorrect")
    else:
        require_recent_sign_in(auth.account_session)

    account_repo = PostgresAccountRepository(session)
    if account_repo.get_account_by_email(payload.new_email) is not None:
        # Unlike anonymous registration/reset-request, this caller is already
        # authenticated -- there is no enumeration risk in telling them the
        # address is taken, since they cannot use that information against
        # anyone but themselves.
        raise HTTPException(status_code=409, detail="an account already exists for this email")

    tokens = PostgresAccountTokenRepository(session)
    # One open change per account: a new request replaces the previous link.
    # Lock order (ADR-030): the account row before its token rows, which
    # also serializes concurrent requests and confirms of this account.
    account_repo.lock_account(account.id)
    tokens.delete_for_account(account.id, purposes=(AccountTokenPurpose.EMAIL_CHANGE,))
    now = datetime.now(timezone.utc)
    token = tokens.create_token(
        # The pending address is bound to the token server-side: confirm takes
        # it from here, never from the link, so the link cannot redirect the
        # change to a mailbox nobody proved.
        account_id=account.id, email=payload.new_email,
        purpose=AccountTokenPurpose.EMAIL_CHANGE,
        token=generate_token(), created_at=now, expires_at=now + _EMAIL_CHANGE_TOKEN_LIFETIME,
    )
    # `email=` in the link only lets the confirm page show the address; the
    # confirm endpoint refuses a link whose address differs from the token's.
    confirm_url = (
        f"{_public_base_url()}/confirm-email-change"
        f"?token={quote(token.token)}&email={quote(payload.new_email)}"
    )
    mail = render_email(
        "email_change", payload.locale, base_url=_public_base_url(), action_url=confirm_url,
        new_email=payload.new_email,
        validity=format_duration(_EMAIL_CHANGE_TOKEN_LIFETIME, payload.locale),
    )
    try:
        email_sender.send(
            to=payload.new_email, subject=mail.subject, body=mail.text, html=mail.html,
        )
    except Exception:
        logger.exception("email change confirmation delivery failed for %s", payload.new_email)
    session.commit()
    return {"status": "confirmation_sent"}


@email_change_router.post("/confirm")
def confirm_email_change(
    payload: EmailConfirmRequest,
    authorization: str | None = Header(default=None),
    session: Session = Depends(get_session), email_sender: EmailSender = Depends(get_email_sender),
) -> dict:
    # A POST, never a GET: link checkers in mail gateways fetch URLs on their
    # own, and the change must wait for the user's click (REQ-SEC-014).
    token, email = payload.token, payload.email
    tokens = PostgresAccountTokenRepository(session)
    pending = tokens.find_unconsumed_token(token, AccountTokenPurpose.EMAIL_CHANGE)
    if pending is None or pending.account_id is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    # Lock order (ADR-030): account row before token rows, like invitation accept.
    account = PostgresAccountRepository(session).lock_account(pending.account_id)
    consumed = tokens.consume_token(token, AccountTokenPurpose.EMAIL_CHANGE)
    # A token without a stored address predates migration 0042; one whose
    # link carries a different address was tampered with. Neither proves the
    # mailbox the account would move to.
    if account is None or consumed is None or consumed.email is None or (
        email is not None and email != consumed.email
    ):
        raise HTTPException(status_code=400, detail="invalid or expired token")
    email = consumed.email
    previous_email = account.email

    account_repo = PostgresAccountRepository(session)
    if account_repo.get_account_by_email(email) is not None:
        # The address was claimed by someone else between the request and
        # this confirm (e.g. a race with another registration) -- refuse
        # rather than raise an IntegrityError from the UPDATE below.
        raise HTTPException(status_code=409, detail="an account already exists for this email")

    try:
        account_repo.update_email(account.id, email)
    except EmailAlreadyRegisteredError:
        # The pre-check above narrows but does not close the race: a second
        # confirm for the same newly-freed address can still slip past it
        # and hit uq_account_email in update_email itself. Same response as
        # the pre-check, so the client sees one consistent 409 either way.
        raise HTTPException(status_code=409, detail="an account already exists for this email")
    now = datetime.now(timezone.utc)
    if account.email_verified_at is None:
        # Following the link proved the new mailbox. This also keeps the
        # revert link below from being swept by a later credential reset,
        # which only unverified accounts get (ADR-030).
        account_repo.mark_email_verified(account.id, now)

    # Every other sign-in ends (REQ-SEC-005). The link may be followed in a
    # browser without a session, or with one of another account; only a
    # session of this very account stays.
    end_other_sign_ins(
        session, account.id, keep_session_id=_own_session_id(session, authorization, account),
    )
    revert = tokens.create_token(
        account_id=account.id, email=previous_email, purpose=AccountTokenPurpose.EMAIL_REVERT,
        token=generate_token(), created_at=now, expires_at=now + _EMAIL_REVERT_TOKEN_LIFETIME,
    )
    # Durable before the notice names it and before the response.
    session.commit()

    locale = account.locale or "de"
    mail = render_email(
        "email_changed_notice", locale, base_url=_public_base_url(),
        action_url=f"{_public_base_url()}/revert-email-change?token={quote(revert.token)}",
        new_email=email, validity=format_duration(_EMAIL_REVERT_TOKEN_LIFETIME, locale),
    )
    try:
        email_sender.send(
            to=previous_email, subject=mail.subject, body=mail.text, html=mail.html,
        )
    except Exception:
        # The change stands either way; never log the token itself.
        logger.exception("email change notice delivery failed for %s", previous_email)
    return {"status": "email_changed"}


def _displaceable(holder: Account) -> bool:
    # The same accounts the abandoned-registration cleanup may delete, apart
    # from age and activity: never verified, not blocked (the block must
    # outlive it), and no role above user, which is given on purpose (ADR-030).
    return (
        holder.email_verified_at is None and holder.blocked_at is None
        and holder.role is Role.USER
    )


def _own_session_id(session: Session, authorization: str | None, account: Account):
    if authorization is None or not authorization.startswith(_BEARER_PREFIX):
        return None
    own = PostgresAccountSessionRepository(session).get_session_by_token(
        authorization[len(_BEARER_PREFIX):]
    )
    return own.id if own is not None and own.account_id == account.id else None


@email_change_router.post("/revert")
def revert_email_change(
    payload: EmailRevertRequest, session: Session = Depends(get_session),
) -> dict:
    """
    The previous address undoes a change it was told about. Whoever made the
    change may hold the account by now, so every way in goes, and the owner
    signs in again through the restored address (REQ-SEC-005).
    """
    tokens = PostgresAccountTokenRepository(session)
    pending = tokens.find_unconsumed_token(payload.token, AccountTokenPurpose.EMAIL_REVERT)
    if pending is None or pending.account_id is None or pending.email is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    account_repo = PostgresAccountRepository(session)
    # Lock order (ADR-030): account rows before token rows.
    account = account_repo.lock_account(pending.account_id)
    if account is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")

    holder = account_repo.get_account_by_email(pending.email)
    if holder is not None and holder.id != account.id:
        holder = account_repo.lock_account(holder.id)
    if holder is not None and holder.id != account.id:
        if not _displaceable(holder):
            # A verified (or deliberately kept) account owns the address now.
            # Refused before the token is consumed, so the link stays usable.
            raise HTTPException(
                status_code=409, detail="an account already exists for this email"
            )
        # A registration of the freed address that nobody proved: it must
        # not block the owner, whose mailbox the revert link has just proven
        # again (REQ-SEC-005).
        account_repo.delete_account(holder.id)

    consumed = tokens.consume_token(payload.token, AccountTokenPurpose.EMAIL_REVERT)
    if consumed is None:
        raise HTTPException(status_code=400, detail="invalid or expired token")
    try:
        account_repo.update_email(account.id, consumed.email)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status_code=409, detail="an account already exists for this email")
    reset_credentials(session, account.id)
    session.commit()
    return {"status": "email_reverted"}
