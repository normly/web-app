# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""add the email_revert token purpose

After an email change, the previous address receives a link that restores
it. Its token carries the account and the address to restore, so it takes
the same "both account_id and email" shape as email_change (0042).

Revision ID: 0043
Revises: 0042
Create Date: 2026-11-29
"""

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None

_PURPOSE = "account_token_purpose"
_OLD_VALUES = ("password_reset", "email_verification", "magic_link", "email_change")
_NEW_VALUES = _OLD_VALUES + ("email_revert",)

_SHAPE = "ck_account_token_account_or_email"
_OLD_SHAPE = (
    "(purpose = 'email_change' AND account_id IS NOT NULL)"
    " OR (purpose <> 'email_change' AND (account_id IS NULL) != (email IS NULL))"
)
_NEW_SHAPE = (
    "(purpose IN ('email_change', 'email_revert') AND account_id IS NOT NULL)"
    " OR (purpose NOT IN ('email_change', 'email_revert')"
    " AND (account_id IS NULL) != (email IS NULL))"
)


def _values_sql(values: tuple[str, ...]) -> str:
    quoted = ", ".join(f"'{v}'" for v in values)
    return f"purpose IN ({quoted})"


def upgrade() -> None:
    op.drop_constraint(_PURPOSE, "account_token", type_="check")
    op.create_check_constraint(_PURPOSE, "account_token", _values_sql(_NEW_VALUES))
    op.drop_constraint(_SHAPE, "account_token", type_="check")
    op.create_check_constraint(_SHAPE, "account_token", _NEW_SHAPE)


def downgrade() -> None:
    # Revert links have no shape in the old constraints. Dropping them only
    # removes the option to undo an email change that already happened.
    op.execute(sa.text("DELETE FROM account_token WHERE purpose = 'email_revert'"))
    op.drop_constraint(_SHAPE, "account_token", type_="check")
    op.create_check_constraint(_SHAPE, "account_token", _OLD_SHAPE)
    op.drop_constraint(_PURPOSE, "account_token", type_="check")
    op.create_check_constraint(_PURPOSE, "account_token", _values_sql(_OLD_VALUES))
