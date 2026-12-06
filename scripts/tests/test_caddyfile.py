# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors
"""
Static checks of the edge Caddyfile (REQ-SEC-014). The live behaviour is
checked by hand with the pinned Caddy image, see docs/guide/operations.md.
"""

import re
from pathlib import Path

CADDYFILE = Path(__file__).resolve().parents[2] / "docker" / "caddy" / "Caddyfile"


def _directives() -> str:
    # Comments out: they mention directives without setting them.
    return "\n".join(
        line.split("#", 1)[0] for line in CADDYFILE.read_text(encoding="utf-8").splitlines()
    )


def test_methods_the_frontend_cannot_handle_answer_405_at_the_edge():
    """
    Next.js fails with 500 on TRACE, TRACK and CONNECT before any of the
    application's code runs; the edge answers them instead.
    """
    text = _directives()
    matcher = re.search(r"^\s*@(\S+)\s+method\s+(.+)$", text, re.MULTILINE)
    assert matcher is not None, "no method matcher in the Caddyfile"
    name, methods = matcher.group(1), set(matcher.group(2).split())
    assert {"TRACE", "TRACK", "CONNECT"} <= methods

    respond = re.search(rf"^\s*respond\s+@{re.escape(name)}\s+405\s*$", text, re.MULTILINE)
    assert respond is not None, "the matched methods do not answer 405"
    allow = re.search(rf"^\s*header\s+@{re.escape(name)}\s+Allow\s+\"[^\"]+\"", text, re.MULTILINE)
    assert allow is not None, "the 405 answer names no allowed methods"
