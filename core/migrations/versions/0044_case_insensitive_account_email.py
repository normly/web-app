# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""one account per address in any spelling; sign-in attempt counters

Account addresses become canonical (trimmed, lower-cased) and unique on
lower(email), so `A@x.org` and `a@x.org` can no longer be two accounts. Two
existing accounts whose addresses differ only in spelling cannot be merged
automatically -- they may belong to different people, and merging would hand
one of them the other's data -- so the upgrade stops and names them by id for
an operator to resolve (docs/guide/operations.md, "Sign-in rate limits").

Also adds auth_rate_limit_bucket for the sign-in and mail limits
(REQ-SEC-006).

Revision ID: 0044
Revises: 0043
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    groups = connection.execute(sa.text(
        "SELECT array_agg(id::text ORDER BY created_at, id::text) FROM account"
        " GROUP BY lower(btrim(email)) HAVING count(*) > 1"
    )).scalars().all()
    if groups:
        # Ids only: the addresses are personal data and end up in deploy logs.
        listing = "; ".join(", ".join(ids) for ids in groups)
        raise RuntimeError(
            "migration 0044: accounts share an address up to case or surrounding "
            f"space; resolve them before upgrading (groups of account ids: {listing})"
        )

    connection.execute(sa.text(
        "UPDATE account SET email = lower(btrim(email)) WHERE email <> lower(btrim(email))"
    ))
    op.drop_constraint("uq_account_email", "account", type_="unique")
    op.create_index(
        "uq_account_email_lower", "account", [sa.text("lower(email)")], unique=True,
    )

    op.create_table(
        "auth_rate_limit_bucket",
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("window_start", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_auth_rate_limit_bucket_window_start", "auth_rate_limit_bucket", ["window_start"],
    )


def downgrade() -> None:
    # The counters are transient; the canonical spelling of the addresses
    # stays, since the original spelling was never kept.
    op.drop_index("ix_auth_rate_limit_bucket_window_start", table_name="auth_rate_limit_bucket")
    op.drop_table("auth_rate_limit_bucket")
    op.drop_index("uq_account_email_lower", table_name="account")
    op.create_unique_constraint("uq_account_email", "account", ["email"])
