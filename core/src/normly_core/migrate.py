# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
Run the Alembic migrations to head from environment configuration.

`alembic.ini` deliberately leaves `sqlalchemy.url` empty so no connection
string is ever committed; tests inject the URL programmatically
(core/tests/conftest.py). This module is the same injection as a command,
for the Compose `migrate` one-shot service and for operators:

    NORMLY_DATABASE_URL=postgresql+psycopg://... python -m normly_core.migrate

Idempotent: a second run against a migrated database is a no-op.

Refuses to run when the URL carries an empty or placeholder password
(REQ-SEC-013). Every service waits for this one-shot, so the whole stack then
stays down instead of starting on a guessable database password.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

DATABASE_URL_ENV_VAR = "NORMLY_DATABASE_URL"
#: Directory holding `alembic.ini` and `migrations/`; the container image
#: copies `core/` to /app/core, local runs point this at the checkout.
CORE_DIR_ENV_VAR = "NORMLY_CORE_DIR"
DEFAULT_CORE_DIR = Path("/app/core")
#: Passwords from old example configurations. An explicitly empty password
#: ("user:@host", the shape .env.example ships) is refused too; a URL without
#: any password (peer, certificate or ~/.pgpass authentication) is fine.
PLACEHOLDER_PASSWORDS = frozenset({"", "change-me", "changeme"})


def has_placeholder_password(database_url: str) -> bool:
    password = make_url(database_url).password
    return password is not None and password.lower() in PLACEHOLDER_PASSWORDS


def _alembic_config(database_url: str, core_dir: Path) -> Config:
    config = Config(str(core_dir / "alembic.ini"))
    config.set_main_option("script_location", str(core_dir / "migrations"))
    # configparser interpolation treats "%" specially; percent-encoded
    # passwords (p%2Fx) must survive the round trip.
    config.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    return config


def upgrade_to_head(database_url: str, core_dir: Path) -> None:
    command.upgrade(_alembic_config(database_url, core_dir), "head")


def main(argv: list[str] | None = None) -> int:
    database_url = os.environ.get(DATABASE_URL_ENV_VAR)
    if not database_url:
        print(f"{DATABASE_URL_ENV_VAR} environment variable is required", file=sys.stderr)
        return 1
    if has_placeholder_password(database_url):
        print(
            f"the password in {DATABASE_URL_ENV_VAR} is empty or an example value; "
            "generate one with `openssl rand -hex 32` and set it in .env, for the "
            "bundled database in both password settings (docs/guide/self-hosting.md)",
            file=sys.stderr,
        )
        return 1
    core_dir = Path(os.environ.get(CORE_DIR_ENV_VAR, DEFAULT_CORE_DIR))
    if not (core_dir / "alembic.ini").is_file():
        print(
            f"no alembic.ini in {core_dir} (set {CORE_DIR_ENV_VAR} to the core/ directory)",
            file=sys.stderr,
        )
        return 1
    upgrade_to_head(database_url, core_dir)
    print("migrations: at head")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
