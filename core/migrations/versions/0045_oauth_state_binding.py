# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""bind OAuth states to the starting browser; PKCE verifier and nonce

Each state row now carries the hash of the BFF's browser cookie value, the
PKCE code verifier and the OpenID nonce (REQ-SEC-009). Open states from
before cannot gain a binding, so they are dropped; they live ten minutes,
and an affected sign-in only has to be started again.

Revision ID: 0045
Revises: 0044
Create Date: 2026-12-01
"""

import sqlalchemy as sa
from alembic import op

revision = "0045"
down_revision = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM oauth_state")
    op.add_column("oauth_state", sa.Column("binding_hash", sa.String, nullable=False))
    op.add_column("oauth_state", sa.Column("code_verifier", sa.String, nullable=False))
    op.add_column("oauth_state", sa.Column("nonce", sa.String, nullable=False))


def downgrade() -> None:
    op.drop_column("oauth_state", "nonce")
    op.drop_column("oauth_state", "code_verifier")
    op.drop_column("oauth_state", "binding_hash")
