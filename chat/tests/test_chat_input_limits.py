# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Limits on what a chat request may store (REQ-SEC-010)."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from normly_chat.accounts_client import ChatAccountIdentity
from normly_chat.budget_settings import BudgetSettings
from normly_chat.dependencies import get_accounts_client, get_api_client, get_budget_settings
from normly_core.graph.postgres.orm import ChatMessageORM, ChatSessionORM
from normly_core.graph.postgres.repositories import PostgresAccountRepository

_STRUCTURAL = "Ist DIN EN ISO 9001 noch gültig?"


class _NoDocumentApiClient:
    def search_document(self, issuer, designation, jurisdiction):
        return None


class _AccountsByToken:
    """Bearer <email> signs in as the account created for that address."""

    def __init__(self, accounts):
        self._accounts = accounts

    def validate_session(self, session_token):
        account = self._accounts.get(session_token)
        return ChatAccountIdentity(account_id=account.id, email=account.email) if account else None


@pytest.fixture()
def signed_in(client, db_session):
    accounts = {
        email: PostgresAccountRepository(db_session).create_account(email=email, password_hash=None)
        for email in ("limit-a@example.de", "limit-b@example.de")
    }
    client.app.dependency_overrides[get_api_client] = lambda: _NoDocumentApiClient()
    client.app.dependency_overrides[get_accounts_client] = lambda: _AccountsByToken(accounts)
    client.app.dependency_overrides[get_budget_settings] = lambda: BudgetSettings.from_env({
        "NORMLY_CHAT_SESSIONS_PER_ACCOUNT_DAILY": "2",
        "NORMLY_CHAT_QUESTIONS_PER_ACCOUNT_DAILY": "3",
    })
    return accounts


def _ask(client, email=None, *, jurisdiction="DE", message=_STRUCTURAL, session_token=None):
    headers = {"Authorization": f"Bearer {email}"} if email else {}
    body = {"jurisdiction": jurisdiction, "language": "de", "message": message}
    if session_token is not None:
        body["session_token"] = session_token
    return client.post("/v1/chat", json=body, headers=headers)


def _stored(db_session):
    return tuple(
        db_session.execute(select(func.count()).select_from(orm)).scalar_one()
        for orm in (ChatSessionORM, ChatMessageORM)
    )


@pytest.mark.parametrize("jurisdiction", ["XX", "de", "Q" * 30_000, "D\x00"])
def test_a_jurisdiction_the_instance_does_not_serve_is_refused(client, db_session, jurisdiction):
    before = _stored(db_session)

    response = _ask(client, jurisdiction=jurisdiction)

    assert response.status_code == 400
    assert _stored(db_session) == before


@pytest.mark.parametrize("jurisdiction", ["DE", "EU"])
def test_every_served_jurisdiction_is_answered(client, jurisdiction):
    client.app.dependency_overrides[get_api_client] = lambda: _NoDocumentApiClient()

    assert _ask(client, jurisdiction=jurisdiction).status_code == 200


@pytest.mark.parametrize("session_token", ["a\x00b", "a b", "x" * 257])
def test_a_malformed_chat_session_token_is_refused(client, db_session, signed_in, session_token):
    before = _stored(db_session)

    response = _ask(client, "limit-a@example.de", session_token=session_token)

    assert response.status_code == 400
    assert _stored(db_session) == before


@pytest.mark.parametrize("message", ["a\x00b", "a\x1bb"])
def test_a_message_with_a_control_character_is_refused(client, message):
    assert _ask(client, message=message).status_code == 400


def test_a_message_with_line_breaks_is_answered(client):
    client.app.dependency_overrides[get_api_client] = lambda: _NoDocumentApiClient()

    assert _ask(client, message="Ist DIN EN ISO 9001\nnoch gültig?").status_code == 200


def _assert_storage_limit(response, before, db_session):
    assert response.status_code == 429
    detail = response.json()["detail"]
    assert detail["reason"] == "storage_limit_reached"
    assert detail["anonymous"] is False
    # The request may have run on either side of midnight UTC.
    today = datetime.now(timezone.utc).date()
    assert detail["resets_at"] in {
        f"{(today + timedelta(days=offset)).isoformat()}T00:00:00Z" for offset in (0, 1)
    }
    assert 0 < int(response.headers["Retry-After"]) <= 86_400
    assert _stored(db_session) == before


def test_new_chats_beyond_the_daily_limit_are_refused(client, db_session, signed_in):
    for _ in range(2):
        assert _ask(client, "limit-a@example.de").status_code == 200
    before = _stored(db_session)

    _assert_storage_limit(_ask(client, "limit-a@example.de"), before, db_session)
    # Another account is unaffected.
    assert _ask(client, "limit-b@example.de").status_code == 200


def test_questions_beyond_the_daily_limit_are_refused_even_in_an_open_chat(
    client, db_session, signed_in,
):
    token = _ask(client, "limit-a@example.de").json()["session_token"]
    for _ in range(2):
        assert _ask(client, "limit-a@example.de", session_token=token).status_code == 200
    before = _stored(db_session)

    _assert_storage_limit(
        _ask(client, "limit-a@example.de", session_token=token), before, db_session,
    )


def test_anonymous_questions_store_nothing_and_are_not_counted(client, db_session, signed_in):
    before = _stored(db_session)

    for _ in range(4):
        assert _ask(client).status_code == 200

    assert _stored(db_session) == before
