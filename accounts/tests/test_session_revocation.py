# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Sessions end on credential and address changes (REQ-SEC-005)."""

import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from normly_accounts.google_oauth import GoogleProfile
from normly_core.graph.domain import AccountTokenPurpose, BlockReason
from normly_core.graph.postgres.orm import AccountTokenORM
from normly_core.graph.postgres.repositories import (
    PostgresAccountGoogleIdentityRepository,
    PostgresAccountRepository,
    PostgresAccountSessionRepository,
    PostgresOAuthStateRepository,
)
from tests.auth_support import register_and_sign_in

_PASSWORD = "first secret"


def _register(client, email, password=_PASSWORD):
    response = register_and_sign_in(client, {"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["session_token"]


def _login(client, email, password=_PASSWORD):
    response = client.post("/v1/accounts/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()["session_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _session_valid(client, token) -> bool:
    return client.get("/v1/accounts/session", headers=_auth(token)).status_code == 200


def _link_token(email_sender, to, path):
    for mail in reversed(email_sender.sent):
        if mail["to"] == to:
            match = re.search(rf"/{path}\?token=([^&\s]+)", mail["body"])
            if match:
                return match.group(1)
    raise AssertionError(f"no {path} link sent to {to}")


def _verification_token(db_session, email):
    account = PostgresAccountRepository(db_session).get_account_by_email(email)
    return db_session.execute(
        select(AccountTokenORM.token).where(
            AccountTokenORM.account_id == account.id,
            AccountTokenORM.purpose == AccountTokenPurpose.EMAIL_VERIFICATION,
        )
    ).scalar_one()


def _reset(client, email_sender, email, new_password):
    client.post("/v1/accounts/password-reset/request", json={"email": email})
    token = _link_token(email_sender, email, "reset-password")
    return client.post(
        "/v1/accounts/password-reset/confirm", json={"token": token, "new_password": new_password}
    )


def _open_tokens(db_session, account_id, purpose):
    db_session.expire_all()
    return db_session.execute(
        select(AccountTokenORM).where(
            AccountTokenORM.account_id == account_id,
            AccountTokenORM.purpose == purpose,
            AccountTokenORM.used_at.is_(None),
        )
    ).scalars().all()


# --- Password change ---

def test_a_password_change_ends_every_other_session(client):
    first = _register(client, "pw-change@example.de")
    second = _login(client, "pw-change@example.de")

    response = client.post(
        "/v1/accounts/password",
        json={"current_password": _PASSWORD, "new_password": "second secret"},
        headers=_auth(second),
    )

    assert response.status_code == 200
    assert not _session_valid(client, first)
    assert _session_valid(client, second)


def test_a_password_change_discards_open_reset_links(client, db_session, email_sender):
    token = _register(client, "pw-change-reset@example.de")
    client.post("/v1/accounts/password-reset/request", json={"email": "pw-change-reset@example.de"})
    reset_token = _link_token(email_sender, "pw-change-reset@example.de", "reset-password")

    client.post(
        "/v1/accounts/password",
        json={"current_password": _PASSWORD, "new_password": "second secret"},
        headers=_auth(token),
    )

    response = client.post(
        "/v1/accounts/password-reset/confirm",
        json={"token": reset_token, "new_password": "attacker secret"},
    )
    assert response.status_code == 400


# --- Password reset ---

def test_a_password_reset_ends_every_session(client, db_session, email_sender):
    first = _register(client, "reset-all@example.de")
    second = _login(client, "reset-all@example.de")

    response = _reset(client, email_sender, "reset-all@example.de", "second secret")

    assert response.status_code == 200
    assert not _session_valid(client, first)
    assert not _session_valid(client, second)
    assert _login(client, "reset-all@example.de", "second secret")


def test_a_reset_of_a_foreign_registration_removes_the_registrants_way_in(
    client, db_session, email_sender
):
    # Someone registers the address first; its owner later resets the password.
    attacker = _register(client, "pre-hijack-reset@example.de", "attacker secret")

    response = _reset(client, email_sender, "pre-hijack-reset@example.de", "owner secret")

    assert response.status_code == 200
    assert not _session_valid(client, attacker)
    account = PostgresAccountRepository(db_session).get_account_by_email(
        "pre-hijack-reset@example.de"
    )
    db_session.expire_all()
    account = PostgresAccountRepository(db_session).get_account_by_id(account.id)
    # The reset proved the mailbox.
    assert account.email_verified_at is not None
    assert client.post(
        "/v1/accounts/login",
        json={"email": "pre-hijack-reset@example.de", "password": "attacker secret"},
    ).status_code == 401


def test_a_reset_of_a_verified_account_keeps_its_google_link(client, db_session, email_sender):
    _register(client, "reset-google@example.de")
    accounts = PostgresAccountRepository(db_session)
    account = accounts.get_account_by_email("reset-google@example.de")
    accounts.mark_email_verified(account.id, datetime.now(timezone.utc))
    PostgresAccountGoogleIdentityRepository(db_session).link_google_identity(
        account_id=account.id, google_subject_id="reset-google-sub"
    )

    _reset(client, email_sender, "reset-google@example.de", "second secret")

    assert PostgresAccountGoogleIdentityRepository(db_session).has_google_identity(account.id)


# --- Email verification ---

def test_verification_of_a_password_account_requires_its_password(client, db_session):
    _register(client, "verify-pw@example.de")
    token = _verification_token(db_session, "verify-pw@example.de")

    missing = client.post("/v1/accounts/verify-email", json={"token": token})
    wrong = client.post(
        "/v1/accounts/verify-email", json={"token": token, "password": "not it"}
    )

    assert missing.status_code == 401
    assert missing.json()["detail"] == "password_required"
    assert wrong.status_code == 401
    assert wrong.json()["detail"] == "password_incorrect"
    account = PostgresAccountRepository(db_session).get_account_by_email("verify-pw@example.de")
    assert account.email_verified_at is None


def test_a_failed_password_check_keeps_the_verification_link_usable(client, db_session):
    _register(client, "verify-retry@example.de")
    token = _verification_token(db_session, "verify-retry@example.de")

    client.post("/v1/accounts/verify-email", json={"token": token, "password": "not it"})
    response = client.post(
        "/v1/accounts/verify-email", json={"token": token, "password": _PASSWORD}
    )

    assert response.status_code == 200
    assert response.json()["account"]["email_verified"] is True


def test_verification_signs_in_and_ends_the_sessions_from_before(client, db_session):
    before = _register(client, "verify-session@example.de")
    token = _verification_token(db_session, "verify-session@example.de")

    response = client.post(
        "/v1/accounts/verify-email", json={"token": token, "password": _PASSWORD}
    )

    assert response.status_code == 200
    assert not _session_valid(client, before)
    assert _session_valid(client, response.json()["session_token"])


def test_verification_of_a_passwordless_account_resets_its_sign_in_data(client, db_session):
    # A Google identity asserting an address it never proved created this account.
    accounts = PostgresAccountRepository(db_session)
    account = accounts.create_account(email="verify-google@example.de", password_hash=None)
    PostgresAccountGoogleIdentityRepository(db_session).link_google_identity(
        account_id=account.id, google_subject_id="unverified-sub"
    )
    now = datetime.now(timezone.utc)
    PostgresAccountSessionRepository(db_session).create_session(
        account_id=account.id, session_token="google-claimant", created_at=now,
        expires_at=now + timedelta(days=30),
    )
    client.post("/v1/accounts/verify-email/resend", json={"email": "verify-google@example.de"})
    token = _verification_token(db_session, "verify-google@example.de")

    response = client.post("/v1/accounts/verify-email", json={"token": token})

    assert response.status_code == 200
    assert not _session_valid(client, "google-claimant")
    assert not PostgresAccountGoogleIdentityRepository(db_session).has_google_identity(account.id)


def test_verify_email_refuses_a_blocked_account_without_consuming_the_link(client, db_session):
    _register(client, "verify-blocked@example.de")
    token = _verification_token(db_session, "verify-blocked@example.de")
    accounts = PostgresAccountRepository(db_session)
    account = accounts.get_account_by_email("verify-blocked@example.de")
    accounts.block_account(
        account.id, reason=BlockReason.ABUSE, blocked_at=datetime.now(timezone.utc)
    )

    response = client.post(
        "/v1/accounts/verify-email", json={"token": token, "password": _PASSWORD}
    )

    assert response.status_code == 403
    assert _open_tokens(db_session, account.id, AccountTokenPurpose.EMAIL_VERIFICATION)


# --- Google link ---

def test_a_google_link_to_a_foreign_registration_removes_the_registrants_way_in(
    client, db_session
):
    from normly_accounts.dependencies import get_google_oauth_client

    attacker = _register(client, "pre-hijack-google@example.de", "attacker secret")
    profile = GoogleProfile(
        subject_id="owner-sub", email="pre-hijack-google@example.de", email_verified=True
    )

    class _Fake:
        def exchange_code(self, code, redirect_uri):
            return profile

    client.app.dependency_overrides[get_google_oauth_client] = lambda: _Fake()
    now = datetime.now(timezone.utc)
    PostgresOAuthStateRepository(db_session).create_state(
        state="owner-state", created_at=now, expires_at=now + timedelta(minutes=10)
    )

    response = client.get(
        "/v1/accounts/google/callback", params={"code": "c", "state": "owner-state"}
    )

    assert response.status_code == 200
    assert not _session_valid(client, attacker)
    assert client.post(
        "/v1/accounts/login",
        json={"email": "pre-hijack-google@example.de", "password": "attacker secret"},
    ).status_code == 401


# --- Email change ---

def test_an_email_change_request_requires_the_current_password(client, email_sender):
    token = _register(client, "change-pw@example.de")

    missing = client.post(
        "/v1/accounts/email/change", json={"new_email": "x1@example.de"}, headers=_auth(token)
    )
    wrong = client.post(
        "/v1/accounts/email/change",
        json={"new_email": "x1@example.de", "current_password": "not it"},
        headers=_auth(token),
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert not any(mail["to"] == "x1@example.de" for mail in email_sender.sent)


def _passwordless_session(db_session, email, age):
    account = PostgresAccountRepository(db_session).create_account(email=email, password_hash=None)
    created = datetime.now(timezone.utc) - age
    PostgresAccountSessionRepository(db_session).create_session(
        account_id=account.id, session_token=f"session-{email}", created_at=created,
        expires_at=created + timedelta(days=30),
    )
    return f"session-{email}"


def test_a_passwordless_email_change_needs_a_recent_sign_in(client, db_session):
    stale = _passwordless_session(db_session, "stale@example.de", timedelta(minutes=11))
    fresh = _passwordless_session(db_session, "fresh@example.de", timedelta(minutes=1))

    refused = client.post(
        "/v1/accounts/email/change", json={"new_email": "s2@example.de"}, headers=_auth(stale)
    )
    accepted = client.post(
        "/v1/accounts/email/change", json={"new_email": "f2@example.de"}, headers=_auth(fresh)
    )

    assert refused.status_code == 403
    assert refused.json()["detail"] == "reauthentication_required"
    assert accepted.status_code == 200


def test_a_first_password_needs_a_recent_sign_in_too(client, db_session):
    # Otherwise an old session could set a password and then pass the
    # email-change password check with it.
    stale = _passwordless_session(db_session, "stale-pw@example.de", timedelta(minutes=11))
    fresh = _passwordless_session(db_session, "fresh-pw@example.de", timedelta(minutes=1))

    refused = client.post(
        "/v1/accounts/password", json={"current_password": None, "new_password": "x secret phrase"},
        headers=_auth(stale),
    )
    accepted = client.post(
        "/v1/accounts/password", json={"current_password": None, "new_password": "x secret phrase"},
        headers=_auth(fresh),
    )

    assert refused.status_code == 403
    assert refused.json()["detail"] == "reauthentication_required"
    assert accepted.status_code == 200


def _change_email(client, email_sender, token, new, confirm_headers=None):
    response = client.post(
        "/v1/accounts/email/change",
        json={"new_email": new, "current_password": _PASSWORD}, headers=_auth(token),
    )
    assert response.status_code == 200
    change_token = _link_token(email_sender, new, "confirm-email-change")
    return client.get(
        "/v1/accounts/email/confirm", params={"token": change_token, "email": new},
        headers=confirm_headers or {},
    )


def test_a_confirmed_email_change_notifies_the_old_address(client, email_sender):
    token = _register(client, "notice-old@example.de")

    response = _change_email(client, email_sender, token, "notice-new@example.de")

    assert response.status_code == 200
    notice = email_sender.sent[-1]
    assert notice["to"] == "notice-old@example.de"
    assert "notice-new@example.de" in notice["body"]
    assert "/revert-email-change?token=" in notice["body"]


def test_a_confirmed_email_change_ends_the_other_sessions(client, email_sender):
    requesting = _register(client, "change-sessions@example.de")
    other = _login(client, "change-sessions@example.de")

    _change_email(
        client, email_sender, requesting, "change-sessions-new@example.de",
        confirm_headers=_auth(requesting),
    )

    assert _session_valid(client, requesting)
    assert not _session_valid(client, other)


def test_a_confirm_without_a_session_of_the_account_ends_every_session(client, email_sender):
    requesting = _register(client, "change-all@example.de")

    _change_email(client, email_sender, requesting, "change-all-new@example.de")

    assert not _session_valid(client, requesting)


def test_a_new_email_change_request_replaces_the_open_one(client, db_session, email_sender):
    token = _register(client, "change-twice@example.de")
    for new in ("twice-1@example.de", "twice-2@example.de"):
        client.post(
            "/v1/accounts/email/change",
            json={"new_email": new, "current_password": _PASSWORD}, headers=_auth(token),
        )
    first = _link_token(email_sender, "twice-1@example.de", "confirm-email-change")

    response = client.get(
        "/v1/accounts/email/confirm", params={"token": first, "email": "twice-1@example.de"}
    )

    assert response.status_code == 400


def test_the_revert_link_restores_the_address_and_removes_every_way_in(
    client, db_session, email_sender
):
    # The PoC chain: a stolen session moves the account, the new mailbox resets the password.
    token = _register(client, "revert-old@example.de")
    _change_email(client, email_sender, token, "revert-new@example.de")
    revert_token = _link_token(email_sender, "revert-old@example.de", "revert-email-change")
    _reset(client, email_sender, "revert-new@example.de", "attacker secret")
    attacker = _login(client, "revert-new@example.de", "attacker secret")

    response = client.post("/v1/accounts/email/revert", json={"token": revert_token})

    assert response.status_code == 200
    db_session.expire_all()
    account = PostgresAccountRepository(db_session).get_account_by_email("revert-old@example.de")
    assert account is not None
    assert account.password_hash is None
    assert not _session_valid(client, attacker)
    assert client.post("/v1/accounts/email/revert", json={"token": revert_token}).status_code == 400


def test_the_revert_link_survives_a_later_email_change(client, email_sender):
    token = _register(client, "revert-chain@example.de")
    _change_email(
        client, email_sender, token, "revert-chain-2@example.de", confirm_headers=_auth(token),
    )
    revert_token = _link_token(email_sender, "revert-chain@example.de", "revert-email-change")
    _change_email(
        client, email_sender, token, "revert-chain-3@example.de", confirm_headers=_auth(token),
    )

    response = client.post("/v1/accounts/email/revert", json={"token": revert_token})

    assert response.status_code == 200


def test_the_revert_link_displaces_an_unverified_registration_of_the_old_address(
    client, db_session, email_sender
):
    # Nobody proved the mailbox behind that registration; the revert link did.
    token = _register(client, "revert-squat@example.de")
    _change_email(client, email_sender, token, "revert-squat-new@example.de")
    revert_token = _link_token(email_sender, "revert-squat@example.de", "revert-email-change")
    squatter = _register(client, "revert-squat@example.de", "squatter secret")

    response = client.post("/v1/accounts/email/revert", json={"token": revert_token})

    assert response.status_code == 200
    assert not _session_valid(client, squatter)
    db_session.expire_all()
    restored = PostgresAccountRepository(db_session).get_account_by_email("revert-squat@example.de")
    assert restored.email_verified_at is not None


def test_the_revert_link_is_refused_once_a_verified_account_holds_the_old_address(
    client, db_session, email_sender
):
    token = _register(client, "revert-taken@example.de")
    _change_email(client, email_sender, token, "revert-taken-new@example.de")
    revert_token = _link_token(email_sender, "revert-taken@example.de", "revert-email-change")
    _register(client, "revert-taken@example.de")
    accounts = PostgresAccountRepository(db_session)
    holder = accounts.get_account_by_email("revert-taken@example.de")
    accounts.mark_email_verified(holder.id, datetime.now(timezone.utc))

    response = client.post("/v1/accounts/email/revert", json={"token": revert_token})

    assert response.status_code == 409
    assert _open_tokens(db_session, PostgresAccountRepository(db_session).get_account_by_email(
        "revert-taken-new@example.de").id, AccountTokenPurpose.EMAIL_REVERT)


# --- Blocked accounts and the absolute session lifetime ---

def test_a_blocked_account_cannot_use_a_reset_link_issued_before_the_block(
    client, db_session, email_sender
):
    _register(client, "reset-blocked@example.de")
    client.post("/v1/accounts/password-reset/request", json={"email": "reset-blocked@example.de"})
    reset_token = _link_token(email_sender, "reset-blocked@example.de", "reset-password")
    accounts = PostgresAccountRepository(db_session)
    account = accounts.get_account_by_email("reset-blocked@example.de")
    accounts.block_account(
        account.id, reason=BlockReason.ABUSE, blocked_at=datetime.now(timezone.utc)
    )

    response = client.post(
        "/v1/accounts/password-reset/confirm",
        json={"token": reset_token, "new_password": "second secret"},
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "account_blocked"


def _aged_session(db_session, email, age):
    account = PostgresAccountRepository(db_session).create_account(
        email=email, password_hash=None
    )
    now = datetime.now(timezone.utc)
    # Kept alive by activity: the sliding expiry is still in the future.
    return PostgresAccountSessionRepository(db_session).create_session(
        account_id=account.id, session_token=f"aged-{email}", created_at=now - age,
        expires_at=now + timedelta(days=20),
    )


def test_a_session_ends_after_its_absolute_lifetime_despite_activity(client, db_session):
    old = _aged_session(db_session, "aged-out@example.de", timedelta(days=91))

    assert client.get("/v1/accounts/session", headers=_auth(old.session_token)).status_code == 401
    assert client.get("/v1/accounts/export", headers=_auth(old.session_token)).status_code == 401


def test_activity_does_not_extend_a_session_past_its_absolute_lifetime(client, db_session):
    aged = _aged_session(db_session, "aged-capped@example.de", timedelta(days=80))

    assert client.get("/v1/accounts/session", headers=_auth(aged.session_token)).status_code == 200

    db_session.expire_all()
    [extended] = PostgresAccountSessionRepository(db_session).list_sessions_for_account(
        aged.account_id
    )
    assert extended.expires_at <= aged.created_at + timedelta(days=90)
