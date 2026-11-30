# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from normly_core.graph.postgres.repositories import PostgresAccountRepository

from normly_accounts.credentials import end_other_sign_ins, require_recent_sign_in
from normly_accounts.dependencies import CurrentAuth, get_current_auth, get_session
from normly_accounts.errors import PASSWORD_POLICY_RESPONSES
from normly_accounts.password_policy import MATCHES_EMAIL, password_problem
from normly_accounts.schemas import SetPasswordRequest
from normly_accounts.security import hash_password, verify_password

password_router = APIRouter(prefix="/v1/accounts", tags=["password"])


@password_router.post("/password", responses=PASSWORD_POLICY_RESPONSES)
def set_password(
    payload: SetPasswordRequest, auth: CurrentAuth = Depends(get_current_auth),
    session: Session = Depends(get_session),
) -> dict:
    account = auth.account
    if account.password_hash is not None:
        if payload.current_password is None or not verify_password(
            payload.current_password, account.password_hash
        ):
            raise HTTPException(status_code=401, detail="current password is incorrect")
    else:
        # Passwordless account (Google/magic-link): nothing to compare
        # against, so the sign-in must be fresh. Otherwise an old session
        # could set a password and then pass every password check with it.
        require_recent_sign_in(auth.account_session)
    if password_problem(payload.new_password, email=account.email) == MATCHES_EMAIL:
        # The request body does not carry the address, so this one rule of
        # REQ-SEC-007 is checked here rather than in SetPasswordRequest.
        raise HTTPException(status_code=422, detail=MATCHES_EMAIL)

    PostgresAccountRepository(session).set_password_hash(
        account.id, hash_password(payload.new_password)
    )
    # A new password ends every other way in, so a session someone else
    # holds ends with it (REQ-SEC-005); this request's own session stays.
    end_other_sign_ins(session, account.id, keep_session_id=auth.account_session.id)
    session.commit()
    return {"status": "password_set"}
