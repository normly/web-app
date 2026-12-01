# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
Shared limits for text that callers send and the services store or pass on
(REQ-SEC-010).

PostgreSQL rejects NUL in text and cannot encode a lone surrogate, so such a
value would only fail deep inside a query as a database error. Control
characters have no place in a name either. Refusing them at the request model
turns both into an ordinary 400 before anything is stored.
"""

from __future__ import annotations

import unicodedata
from typing import Annotated, Literal, get_args

from pydantic import AfterValidator, StringConstraints
from pydantic_core import PydanticCustomError

# The jurisdictions the instance serves. Keep in step with
# frontend/src/lib/jurisdiction/constants.ts.
Jurisdiction = Literal["DE", "EU"]
JURISDICTIONS: tuple[str, ...] = get_args(Jurisdiction)
# Any code of the jurisdiction format, served or not: for read-only lookups
# that answer an unserved code with an empty result rather than an error.
JurisdictionCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]

# Every token the services issue is secrets.token_urlsafe output. Anything
# else cannot match a stored token, and a NUL in it would fail in PostgreSQL.
OpaqueToken = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,256}$")]

# Cc: C0/C1 control characters including NUL; Cs: lone surrogates.
_REFUSED_CATEGORIES = frozenset({"Cc", "Cs"})
_LINE_BREAKS_AND_TABS = frozenset("\n\r\t")


def _refusing_control_characters(allowed: frozenset[str]):
    def check(value: str) -> str:
        for character in value:
            if character not in allowed and unicodedata.category(character) in _REFUSED_CATEGORIES:
                raise PydanticCustomError(
                    "control_character", "the text contains a control character",
                )
        return value
    return check


def single_line_text(max_length: int, *, strip: bool = False, min_length: int | None = None):
    """
    Text of at most max_length characters without any control character.
    With strip, surrounding whitespace is removed before the length checks.
    """
    return Annotated[
        str,
        StringConstraints(strip_whitespace=strip, min_length=min_length, max_length=max_length),
        AfterValidator(_refusing_control_characters(frozenset())),
    ]


def multi_line_text(max_length: int | None):
    """
    Like single_line_text, but line breaks and tabs are allowed. None leaves
    the length to the caller, for a limit that is configured at runtime.
    """
    return Annotated[
        str, StringConstraints(max_length=max_length),
        AfterValidator(_refusing_control_characters(_LINE_BREAKS_AND_TABS)),
    ]
