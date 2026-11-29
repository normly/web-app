# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
The caller address behind the trusted reverse proxy, shared by every service
that keys a limit on it (api, chat, accounts).

The proxy APPENDS to X-Forwarded-For, so the rightmost entry is what our own
trusted hop observed; everything left of it is caller-supplied and freely
forgeable. Exactly one hop is trusted, matching the deployment model. This is
only safe because the proxy is the sole path to these services (AGENTS.md):
a caller reaching one directly could otherwise set the header itself.
"""

from __future__ import annotations


def client_origin_address(forwarded_for: str | None, peer: str | None) -> str:
    """The rightmost X-Forwarded-For entry, else the direct peer address."""
    if forwarded_for and forwarded_for.strip():
        return forwarded_for.split(",")[-1].strip()
    return peer or "unknown"
