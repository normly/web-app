# accounts/tests/test_registration.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

import re

from fastapi.testclient import TestClient

from normly_core.graph.postgres.repositories import PostgresAccountRepository


class _RaisingEmailSender:
    """Test double: simulates an unreachable SMTP relay."""

    def send(self, *, to: str, subject: str, body: str, html: str | None = None) -> None:
        raise OSError("simulated SMTP outage")


_NEUTRAL = {"status": "check_your_email"}


def test_register_creates_an_unverified_account_without_signing_in(client, db_session):
    response = client.post(
        "/v1/accounts/register",
        json={"email": "new@example.de", "password": "correct horse battery staple"},
    )

    assert response.status_code == 200
    assert response.json() == _NEUTRAL
    account = PostgresAccountRepository(db_session).get_account_by_email("new@example.de")
    assert account is not None and account.email_verified_at is None


def test_register_answers_an_existing_address_exactly_like_a_new_one(client):
    first = client.post(
        "/v1/accounts/register",
        json={"email": "taken@example.de", "password": "correct horse battery staple"},
    )
    again = client.post(
        "/v1/accounts/register",
        json={"email": "taken@example.de", "password": "a different password"},
    )

    assert (again.status_code, again.json()) == (first.status_code, first.json())


def test_register_with_an_existing_address_mails_its_owner_and_changes_nothing(
    client, email_sender, db_session,
):
    client.post(
        "/v1/accounts/register",
        json={"email": "owner@example.de", "password": "correct horse battery staple"},
    )
    before = PostgresAccountRepository(db_session).get_account_by_email("owner@example.de")
    email_sender.sent.clear()

    client.post(
        "/v1/accounts/register",
        json={"email": "Owner@Example.de", "password": "a different password"},
    )

    assert [m["to"] for m in email_sender.sent] == ["owner@example.de"]
    assert email_sender.sent[0]["subject"] == "Du hast bereits ein normly-Konto"
    assert "http://localhost:3000/login" in email_sender.sent[0]["body"]
    assert PostgresAccountRepository(db_session).get_account_by_email("owner@example.de") == before


def test_register_with_the_address_of_a_blocked_account_sends_nothing(
    client, email_sender, db_session,
):
    from datetime import datetime, timezone

    from normly_core.graph.domain import BlockReason

    client.post(
        "/v1/accounts/register",
        json={"email": "blocked-reg@example.de", "password": "correct horse battery staple"},
    )
    repo = PostgresAccountRepository(db_session)
    account = repo.get_account_by_email("blocked-reg@example.de")
    repo.block_account(account.id, reason=BlockReason.ABUSE, blocked_at=datetime.now(timezone.utc))
    email_sender.sent.clear()

    response = client.post(
        "/v1/accounts/register",
        json={"email": "blocked-reg@example.de", "password": "blocked passphrase"},
    )

    assert response.json() == _NEUTRAL
    assert email_sender.sent == []


def test_register_sends_a_verification_email(client, email_sender):
    client.post(
        "/v1/accounts/register",
        json={"email": "verifyme@example.de", "password": "correct horse battery staple"},
    )

    assert len(email_sender.sent) == 1
    assert email_sender.sent[0]["to"] == "verifyme@example.de"


def test_register_verification_email_contains_an_absolute_link(client, email_sender):
    client.post(
        "/v1/accounts/register",
        json={"email": "verifylink@example.de", "password": "correct horse battery staple"},
    )

    body = email_sender.sent[0]["body"]
    match = re.search(r"token=([^&\s]+)", body)
    assert match is not None
    assert "http://localhost:3000/verify-email?token=" in body
    assert match.group(1)


def test_register_still_succeeds_when_email_delivery_fails(
    db_url, monkeypatch, db_session
):
    monkeypatch.setenv("NORMLY_DATABASE_URL", db_url)
    from normly_accounts.dependencies import get_email_sender, get_session
    from normly_accounts.main import create_app

    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_email_sender] = lambda: _RaisingEmailSender()

    with TestClient(app) as raising_client:
        response = raising_client.post(
            "/v1/accounts/register",
            json={"email": "outage@example.de", "password": "correct horse battery staple"},
        )

    # A failed send must not fail registration -- the account is already
    # persisted by the time send() is called, and the spec is explicit that
    # the request itself "does NOT fail" when SMTP is down.
    assert response.status_code == 200
    assert response.json() == _NEUTRAL
    assert PostgresAccountRepository(db_session).get_account_by_email("outage@example.de")


def test_register_mails_in_german_by_default_with_html(client, email_sender):
    client.post(
        "/v1/accounts/register",
        json={"email": "de-default@example.de", "password": "correct horse battery staple"},
    )
    mail = email_sender.sent[0]
    assert mail["subject"] == "Bestätige deine E-Mail-Adresse"
    assert "48 Stunden" in mail["body"]
    assert mail["html"] is not None and 'lang="de"' in mail["html"]


def test_register_stores_the_locale_and_mails_in_it(client, email_sender, db_session):
    response = client.post(
        "/v1/accounts/register",
        json={"email": "en-user@example.de", "password": "correct horse battery staple",
              "locale": "en"},
    )
    assert response.status_code == 200
    assert email_sender.sent[0]["subject"] == "Confirm your email address"
    account = PostgresAccountRepository(db_session).get_account_by_email("en-user@example.de")
    assert account.locale == "en"


def test_register_rejects_an_unsupported_locale(client):
    response = client.post(
        "/v1/accounts/register",
        json={"email": "fr@example.de", "password": "correct horse battery staple",
              "locale": "fr"},
    )
    assert response.status_code == 400
