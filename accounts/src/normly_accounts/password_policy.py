# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
The one rule for every password a person chooses (REQ-SEC-007).

It follows NIST SP 800-63B. A password has at least 12 and at most 128
characters and is not on a bundled list of common passwords. It is not one
character repeated and not the account's own address. There are no
composition rules. Characters are counted after Unicode NFC normalisation,
so a letter typed as one code point or as a base letter plus an accent has
the same length; the hash is taken over the password as typed. The rule
applies when a password is set (registration, reset, change), never at
sign-in: an account from before the rule keeps working until its owner next
sets a password.
"""

from __future__ import annotations

import gzip
import unicodedata
from functools import cache
from importlib import resources

MIN_LENGTH = 12
MAX_LENGTH = 128

TOO_SHORT = "password_too_short"
TOO_LONG = "password_too_long"
TOO_COMMON = "password_too_common"
MATCHES_EMAIL = "password_matches_email"

CODES = frozenset({TOO_SHORT, TOO_LONG, TOO_COMMON, MATCHES_EMAIL})


@cache
def load_common_passwords() -> frozenset[str]:
    # Bundled with the package; nothing is looked up at runtime. The file
    # holds the NFC, case-folded form that password_problem compares.
    packed = (
        resources.files("normly_accounts") / "resources" / "common_passwords.txt.gz"
    ).read_bytes()
    return frozenset(gzip.decompress(packed).decode("utf-8").splitlines())


def _normalise(password: str) -> str:
    return unicodedata.normalize("NFC", password)


def password_problem(password: str, *, email: str | None = None) -> str | None:
    """
    The code of the first rule the password breaks, or None when it keeps
    them all. `email` is the account's canonical address, when known.
    """
    # NFC changes the length by a few characters at most, so an input far
    # beyond the limit is refused before normalising it.
    if len(password) > 4 * MAX_LENGTH:
        return TOO_LONG
    normalised = _normalise(password)
    if len(normalised) > MAX_LENGTH:
        return TOO_LONG
    if len(normalised) < MIN_LENGTH:
        return TOO_SHORT
    folded = normalised.casefold()
    if len(set(folded)) == 1 or folded in load_common_passwords():
        return TOO_COMMON
    if email is not None:
        address = email.casefold()
        if folded in {address, address.partition("@")[0]}:
            return MATCHES_EMAIL
    return None
