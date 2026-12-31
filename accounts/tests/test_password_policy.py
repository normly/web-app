# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""The password policy on every way a password is set (REQ-SEC-007)."""

import uuid
from datetime import datetime, timedelta, timezone

import bcrypt
import pytest
from normly_core.graph.domain import AccountTokenPurpose
from normly_core.graph.postgres.repositories import (
    PostgresAccountRepository,
    PostgresAccountSessionRepository,
    PostgresAccountTokenRepository,
)

from normly_accounts.security import hash_password

GOOD_PASSWORD = "kiwi-tram-41"  # exactly 12 characters, not on the list
LONG_PASSWORD = ("plum ferry lantern quartz " * 5)[:128]

REFUSED = [
    pytest.param("", "password_too_short", id="empty"),
    pytest.param("a", "password_too_short", id="one-character"),
    pytest.param("kiwi-tram-4", "password_too_short", id="eleven-characters"),
    pytest.param(LONG_PASSWORD + "x", "password_too_long", id="129-characters"),
    pytest.param("k" * 100_000, "password_too_long", id="100-kilobytes"),
    pytest.param("password1234", "password_too_common", id="common"),
    pytest.param("PassWord1234", "password_too_common", id="common-other-case"),
    pytest.param("zzzzzzzzzzzzzzzz", "password_too_common", id="one-repeated-character"),
]


def _account(db_session, email: str, password: str | None = "an older password"):
    return PostgresAccountRepository(db_session).create_account(
        email=email, password_hash=hash_password(password) if password else None,
    )


def _reset_token(db_session, account) -> str:
    now = datetime.now(timezone.utc)
    token = f"reset-{uuid.uuid4().hex}"
    PostgresAccountTokenRepository(db_session).create_token(
        account_id=account.id, purpose=AccountTokenPurpose.PASSWORD_RESET, token=token,
        created_at=now, expires_at=now + timedelta(hours=1),
    )
    return token


def _session_headers(db_session, account) -> dict:
    now = datetime.now(timezone.utc)
    session = PostgresAccountSessionRepository(db_session).create_session(
        account_id=account.id, session_token=f"session-{uuid.uuid4().hex}",
        created_at=now, expires_at=now + timedelta(days=30),
    )
    return {"Authorization": f"Bearer {session.session_token}"}


def _register(client, db_session, password, email="policy@example.de"):
    return client.post("/v1/accounts/register", json={"email": email, "password": password})


def _reset(client, db_session, password, email="policy@example.de"):
    token = _reset_token(db_session, _account(db_session, email))
    return client.post(
        "/v1/accounts/password-reset/confirm", json={"token": token, "new_password": password},
    )


def _change(client, db_session, password, email="policy@example.de"):
    headers = _session_headers(db_session, _account(db_session, email))
    return client.post(
        "/v1/accounts/password",
        json={"current_password": "an older password", "new_password": password},
        headers=headers,
    )


ENDPOINTS = [
    pytest.param(_register, id="register"),
    pytest.param(_reset, id="reset"),
    pytest.param(_change, id="change"),
]


@pytest.mark.parametrize("set_password", ENDPOINTS)
@pytest.mark.parametrize(("password", "code"), REFUSED)
def test_a_password_outside_the_policy_is_refused_with_its_code(
    client, db_session, set_password, password, code
):
    response = set_password(client, db_session, password)

    assert response.status_code == 422
    assert response.json() == {"detail": code}



def test_a_refused_registration_creates_no_account(client, db_session):
    response = _register(client, db_session, "a", email="refused@example.de")

    assert response.status_code == 422
    assert PostgresAccountRepository(db_session).get_account_by_email("refused@example.de") is None

@pytest.mark.parametrize("set_password", ENDPOINTS)
def test_the_own_email_address_is_refused_as_a_password(client, db_session, set_password):
    response = set_password(
        client, db_session, "Owner.Name@Example.de", email="owner.name@example.de",
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "password_matches_email"}


@pytest.mark.parametrize("set_password", ENDPOINTS)
@pytest.mark.parametrize("password", [GOOD_PASSWORD, LONG_PASSWORD], ids=["12", "128"])
def test_a_password_inside_the_policy_is_accepted(client, db_session, set_password, password):
    response = set_password(client, db_session, password)

    assert response.status_code == 200, response.text


def test_a_refused_password_leaves_the_reset_link_usable(client, db_session):
    account = _account(db_session, "keep-link@example.de")
    token = _reset_token(db_session, account)

    refused = client.post(
        "/v1/accounts/password-reset/confirm", json={"token": token, "new_password": "short"},
    )
    accepted = client.post(
        "/v1/accounts/password-reset/confirm", json={"token": token, "new_password": GOOD_PASSWORD},
    )

    assert refused.status_code == 422
    assert accepted.status_code == 200


def test_the_own_address_refused_on_reset_leaves_the_link_usable(client, db_session):
    account = _account(db_session, "own-address@example.de")
    token = _reset_token(db_session, account)

    refused = client.post(
        "/v1/accounts/password-reset/confirm",
        json={"token": token, "new_password": "own-address@example.de"},
    )
    accepted = client.post(
        "/v1/accounts/password-reset/confirm", json={"token": token, "new_password": GOOD_PASSWORD},
    )

    assert refused.json() == {"detail": "password_matches_email"}
    assert accepted.status_code == 200


def test_a_malformed_request_stays_a_400_even_with_a_weak_password(client):
    response = client.post(
        "/v1/accounts/register", json={"email": "not an address", "password": "a"},
    )

    assert response.status_code == 400


def test_an_existing_account_with_a_short_password_still_signs_in(client, db_session):
    # A hash from before the policy, in the format accounts used to store.
    legacy_hash = bcrypt.hashpw(b"short", bcrypt.gensalt()).decode()
    PostgresAccountRepository(db_session).create_account(
        email="legacy@example.de", password_hash=legacy_hash,
    )

    response = client.post(
        "/v1/accounts/login", json={"email": "legacy@example.de", "password": "short"},
    )

    assert response.status_code == 200


def test_every_character_of_a_long_password_counts(client, db_session):
    # bcrypt alone reads only the first 72 bytes of what it is given.
    password = ("ferry lantern " * 6)[:100]
    _account(db_session, "long@example.de", password)

    altered = password[:-1] + "#"
    response = client.post(
        "/v1/accounts/login", json={"email": "long@example.de", "password": altered},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "path", ["/v1/accounts/register", "/v1/accounts/password-reset/confirm", "/v1/accounts/password"],
)
def test_the_openapi_schema_documents_the_policy_refusal(client, path):
    schema = client.get("/openapi.json").json()

    refusal = schema["paths"][path]["post"]["responses"]["422"]
    assert "password policy" in refusal["description"]
    assert refusal["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }
