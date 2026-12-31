# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

import uuid
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

CORE_DIR = Path(__file__).parents[2]


def _alembic(db_url) -> Config:
    cfg = Config(str(CORE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(CORE_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def _add_account(engine, account_id, email):
    with engine.begin() as connection:
        connection.execute(
            sa.text("INSERT INTO account (id, email) VALUES (:a, :e)"), {"a": account_id, "e": email},
        )


def _delete_accounts(engine, *ids):
    with engine.begin() as connection:
        connection.execute(sa.text("DELETE FROM account WHERE id = ANY(:ids)"), {"ids": list(ids)})


def test_0044_canonicalises_addresses_and_makes_them_unique_ignoring_case(db_url, migrated_engine):
    cfg = _alembic(db_url)
    account = uuid.uuid4()
    try:
        command.downgrade(cfg, "0043")
        _add_account(migrated_engine, account, "  Mig44.Mixed@Example.DE ")

        command.upgrade(cfg, "head")

        with migrated_engine.connect() as connection:
            email = connection.execute(
                sa.text("SELECT email FROM account WHERE id = :a"), {"a": account},
            ).scalar_one()
        assert email == "mig44.mixed@example.de"
        with pytest.raises(IntegrityError):
            _add_account(migrated_engine, uuid.uuid4(), "MIG44.MIXED@example.de")
    finally:
        command.upgrade(cfg, "head")
        _delete_accounts(migrated_engine, account)


def test_0044_refuses_to_run_while_two_accounts_share_an_address(db_url, migrated_engine):
    cfg = _alembic(db_url)
    first, second = uuid.uuid4(), uuid.uuid4()
    try:
        command.downgrade(cfg, "0043")
        _add_account(migrated_engine, first, "mig44.dup@example.de")
        _add_account(migrated_engine, second, "MIG44.Dup@example.de")

        with pytest.raises(RuntimeError) as excinfo:
            command.upgrade(cfg, "head")

        # Names the accounts by id, never by address (no personal data in logs).
        message = str(excinfo.value)
        assert str(first) in message and str(second) in message
        assert "mig44.dup" not in message.lower()
        with migrated_engine.connect() as connection:
            emails = connection.execute(
                sa.text("SELECT email FROM account WHERE id = ANY(:ids)"),
                {"ids": [first, second]},
            ).scalars().all()
        # Left untouched: the refused upgrade changed nothing.
        assert sorted(emails) == ["MIG44.Dup@example.de", "mig44.dup@example.de"]
    finally:
        _delete_accounts(migrated_engine, first, second)
        command.upgrade(cfg, "head")
