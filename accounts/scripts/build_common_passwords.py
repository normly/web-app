# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
Rebuild accounts' bundled list of common passwords (REQ-SEC-007).

Reads the SecLists word lists named in
src/normly_accounts/resources/README.md, keeps the entries that the length rule
would otherwise let through, in the form the policy compares (NFC,
case-folded), and writes them sorted and gzip-compressed with a fixed
timestamp, so the same inputs give the same bytes. The lists are fetched by
hand at development time; accounts never looks anything up at runtime.

    python accounts/scripts/build_common_passwords.py LIST... \
        > accounts/src/normly_accounts/resources/common_passwords.txt.gz
"""

from __future__ import annotations

import gzip
import sys
import unicodedata

MIN_LENGTH = 12
MAX_LENGTH = 128


def normalise(password: str) -> str:
    return unicodedata.normalize("NFC", password).casefold()


def main(paths: list[str]) -> None:
    entries: set[str] = set()
    for path in paths:
        with open(path, encoding="utf-8", errors="replace") as handle:
            for line in handle:
                entry = normalise(line.rstrip("\r\n"))
                # Undecodable or control characters: noise, not passwords.
                if "�" in entry or not entry.isprintable():
                    continue
                if MIN_LENGTH <= len(entry) <= MAX_LENGTH:
                    entries.add(entry)
    body = "".join(entry + "\n" for entry in sorted(entries)).encode("utf-8")
    sys.stdout.buffer.write(gzip.compress(body, compresslevel=9, mtime=0))


if __name__ == "__main__":
    main(sys.argv[1:])
