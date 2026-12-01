# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""index chat sessions by account and creation time

chat/ counts the sessions and questions an account stored today before it
stores another (REQ-SEC-010); the index keeps that count, and the session
list of an account, from scanning every chat session.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-01
"""

from alembic import op

revision = "0046"
down_revision = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_chat_session_account_id_created_at", "chat_session", ["account_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_chat_session_account_id_created_at", table_name="chat_session")
