# accounts/tests/conftest.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from testcontainers.community.postgres import PostgresContainer

from normly_core.notifications.email import RecordingEmailSender

ACCOUNTS_DIR = Path(__file__).parents[1]
CORE_DIR = ACCOUNTS_DIR.parent / "core"


@pytest.fixture(scope="session")
def postgres_container():
    with PostgresContainer("pgvector/pgvector:pg16", driver="psycopg") as container:
        yield container


@pytest.fixture(scope="session")
def db_url(postgres_container) -> str:
    return postgres_container.get_connection_url()


@pytest.fixture(scope="session")
def migrated_engine(db_url):
    alembic_cfg = Config(str(CORE_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(CORE_DIR / "migrations"))
    alembic_cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)
    yield engine
    engine.dispose()


@pytest.fixture()
def db_session(migrated_engine):
    connection = migrated_engine.connect()
    transaction = connection.begin()
    nested = connection.begin_nested()
    session_factory = sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
    session = session_factory()

    yield session

    session.close()
    if nested.is_active:
        nested.rollback()
    transaction.rollback()
    connection.close()


# Every app a test builds reads its limits from here at start. Generous, so
# that the many tests sharing the TestClient address and a few addresses never
# hit a limit; the tests of the limits themselves set low ones on app.state.
_GENEROUS_AUTH_LIMITS = {
    "NORMLY_AUTH_LOGIN_ATTEMPTS_PER_ADDRESS": "100000",
    "NORMLY_AUTH_LOGIN_FAILURES_PER_ACCOUNT": "100000",
    "NORMLY_AUTH_LOGIN_FAILURES_PER_ACCOUNT_TOTAL": "100000",
    "NORMLY_AUTH_REGISTRATIONS_PER_ADDRESS_HOURLY": "100000",
    "NORMLY_AUTH_MAIL_REQUESTS_PER_ADDRESS_HOURLY": "100000",
    "NORMLY_AUTH_MAILS_PER_RECIPIENT_HOURLY": "100000",
    "NORMLY_AUTH_MAILS_PER_RECIPIENT_TOTAL_HOURLY": "100000",
}


@pytest.fixture(autouse=True)
def _generous_auth_limits(monkeypatch):
    for name, value in _GENEROUS_AUTH_LIMITS.items():
        monkeypatch.setenv(name, value)


@pytest.fixture()
def email_sender():
    return RecordingEmailSender()


@pytest.fixture()
def client(db_url, monkeypatch, db_session, email_sender):
    monkeypatch.setenv("NORMLY_DATABASE_URL", db_url)
    from normly_accounts.dependencies import get_email_sender, get_session
    from normly_accounts.main import create_app

    app = create_app()
    app.dependency_overrides[get_session] = lambda: db_session
    app.dependency_overrides[get_email_sender] = lambda: email_sender

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def real_client(db_url, migrated_engine, monkeypatch, email_sender):
    # Unlike `client`, this does NOT override get_session -- the app builds
    # its own real Session against its own real engine, so get_session()'s
    # own session.commit() at dependency teardown genuinely runs. Use this
    # fixture only for tests that specifically need to prove a write is
    # durable via an independent connection (see test_account_management.py
    # and test_set_password.py for examples) -- everything else should keep
    # using the faster, transactionally-isolated `client` fixture. Rows
    # written through this fixture are genuinely committed and are never
    # rolled back afterwards (unlike `client`, which rolls back via a
    # savepoint after every test), so they persist for the rest of the
    # pytest session -- tests using this fixture must pick collision-proof
    # test data (e.g. a distinctive email) rather than reusing a value
    # another test might also use.
    monkeypatch.setenv("NORMLY_DATABASE_URL", db_url)
    from normly_accounts.dependencies import get_email_sender
    from normly_accounts.main import create_app

    app = create_app()
    app.dependency_overrides[get_email_sender] = lambda: email_sender

    with TestClient(app) as test_client:
        yield test_client
