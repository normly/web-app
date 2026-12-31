# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""index chat sessions by account and messages by session and time

chat/ counts the sessions and questions an account stored today before it
stores another (REQ-SEC-010); the indexes keep those counts, and the session
list of an account, from scanning every chat session and message.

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
    # CONCURRENTLY: chats keep being written while the indexes build. It
    # cannot run inside a transaction, hence the autocommit block.
    with op.get_context().autocommit_block():
        op.create_index(
            "ix_chat_session_account_id_created_at", "chat_session", ["account_id", "created_at"],
            postgresql_concurrently=True, if_not_exists=True,
        )
        op.create_index(
            "ix_chat_message_session_id_created_at", "chat_message", ["session_id", "created_at"],
            postgresql_concurrently=True, if_not_exists=True,
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.drop_index(
            "ix_chat_message_session_id_created_at", table_name="chat_message",
            postgresql_concurrently=True, if_exists=True,
        )
        op.drop_index(
            "ix_chat_session_account_id_created_at", table_name="chat_session",
            postgresql_concurrently=True, if_exists=True,
        )
