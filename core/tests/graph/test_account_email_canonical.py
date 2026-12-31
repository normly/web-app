# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from datetime import datetime, timedelta, timezone

import pytest

from normly_core.graph.domain import AccountTokenPurpose, canonical_email
from normly_core.graph.postgres.repositories import (
    EmailAlreadyRegisteredError,
    PostgresAccountRepository,
    PostgresAccountTokenRepository,
)


def test_canonical_email_trims_and_lowercases():
    assert canonical_email("  Jane.Doe@Example.ORG ") == "jane.doe@example.org"


def test_create_account_stores_the_canonical_address(db_session):
    repo = PostgresAccountRepository(db_session)

    account = repo.create_account(email=" Mixed.Case@Example.de", password_hash="h")

    assert account.email == "mixed.case@example.de"


def test_an_address_differing_only_in_case_is_already_registered(db_session):
    repo = PostgresAccountRepository(db_session)
    repo.create_account(email="case@example.de", password_hash="h")

    with pytest.raises(EmailAlreadyRegisteredError):
        repo.create_account(email="CASE@example.de", password_hash="h")


def test_lookup_by_email_ignores_case_and_surrounding_space(db_session):
    repo = PostgresAccountRepository(db_session)
    account = repo.create_account(email="lookup@example.de", password_hash="h")

    assert repo.get_account_by_email(" LookUp@Example.DE ") == account


def test_update_email_stores_the_canonical_address(db_session):
    repo = PostgresAccountRepository(db_session)
    account = repo.create_account(email="before@example.de", password_hash="h")

    repo.update_email(account.id, "After@Example.de")

    assert repo.get_account_by_id(account.id).email == "after@example.de"


def test_update_email_refuses_a_case_variant_of_another_account(db_session):
    repo = PostgresAccountRepository(db_session)
    repo.create_account(email="taken@example.de", password_hash="h")
    other = repo.create_account(email="other@example.de", password_hash="h")

    with pytest.raises(EmailAlreadyRegisteredError):
        repo.update_email(other.id, "Taken@example.de")


def test_a_token_for_a_bare_address_stores_the_canonical_address(db_session):
    now = datetime.now(timezone.utc)
    token = PostgresAccountTokenRepository(db_session).create_token(
        email="Bare@Example.de", purpose=AccountTokenPurpose.MAGIC_LINK,
        token="canonical-bare", created_at=now, expires_at=now + timedelta(minutes=5),
    )

    assert token.email == "bare@example.de"
