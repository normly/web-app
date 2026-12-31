# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Ending sign-ins when the password or the address of an account changes."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy.orm import Session

from normly_core.graph.domain import AccountSession, AccountTokenPurpose
from normly_core.graph.postgres.repositories import (
    PostgresAccountGoogleIdentityRepository,
    PostgresAccountRepository,
    PostgresAccountSessionRepository,
    PostgresAccountTokenRepository,
)

# Open links that sign in, set a password or move the account. Revert links
# stay: the previous address must be able to undo a change even after
# whoever made it changed the password too (REQ-SEC-005).
_ACCESS_TOKEN_PURPOSES = (
    AccountTokenPurpose.PASSWORD_RESET,
    AccountTokenPurpose.MAGIC_LINK,
    AccountTokenPurpose.EMAIL_CHANGE,
)


# An account without a password proves itself by a fresh sign-in instead.
_REAUTHENTICATION_WINDOW = timedelta(minutes=10)


def require_recent_sign_in(account_session: AccountSession) -> None:
    """
    For an account without a password, before it sets one or moves to another
    address (REQ-SEC-005): a session alone is not enough, only a fresh one.
    """
    if datetime.now(timezone.utc) - account_session.created_at > _REAUTHENTICATION_WINDOW:
        raise HTTPException(status_code=403, detail="reauthentication_required")


def end_other_sign_ins(
    session: Session, account_id: uuid.UUID, *, keep_session_id: uuid.UUID | None = None
) -> None:
    """
    After a password or address change (REQ-SEC-005): every session except
    `keep_session_id` ends, and open access links are discarded.
    """
    PostgresAccountSessionRepository(session).delete_sessions_for_account(
        account_id, except_session_id=keep_session_id
    )
    PostgresAccountTokenRepository(session).delete_for_account(
        account_id, purposes=_ACCESS_TOKEN_PURPOSES
    )


def reset_credentials(session: Session, account_id: uuid.UUID) -> None:
    """
    Every way in that whoever registered the address may hold: sessions,
    Google links, open tokens and the password (ADR-030). The caller holds
    the account row lock (lock order: administrator rows, account row, token
    rows).
    """
    PostgresAccountSessionRepository(session).delete_sessions_for_account(account_id)
    PostgresAccountGoogleIdentityRepository(session).unlink_all_for_account(account_id)
    PostgresAccountTokenRepository(session).delete_for_account(account_id)
    PostgresAccountRepository(session).clear_password_hash(account_id)
