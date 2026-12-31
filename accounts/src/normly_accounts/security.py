# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from __future__ import annotations

import base64
import hashlib
import secrets

import bcrypt


# bcrypt reads at most 72 bytes of its input and ignores the rest, so the
# password is reduced to a fixed-size digest first: every character counts,
# whatever the length (REQ-SEC-007). Base64 keeps the digest free of NUL
# bytes, which bcrypt would also stop at. The prefix names the scheme; a hash
# without it is the plain bcrypt that accounts stored before, and is still
# checked that way until its owner next sets a password.
_SCHEME = "sha256-bcrypt$"


def _digest(password: str) -> bytes:
    return base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())


def hash_password(password: str) -> str:
    return _SCHEME + bcrypt.hashpw(_digest(password), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    # Exactly one bcrypt check either way, so both schemes cost the same.
    if password_hash.startswith(_SCHEME):
        stored = password_hash.removeprefix(_SCHEME).encode("utf-8")
        return bcrypt.checkpw(_digest(password), stored)
    # Cut to bcrypt's 72 bytes here, as bcrypt 4 does by itself; bcrypt 5
    # refuses a longer input instead.
    legacy_input = password.encode("utf-8")[:72]
    return bcrypt.checkpw(legacy_input, password_hash.encode("utf-8"))


def generate_token() -> str:
    """
    A cryptographically random, URL-safe token for session tokens and
    one-time account_token values alike. `token_urlsafe(32)` yields ~43
    characters, well above any brute-force-relevant length.
    """
    return secrets.token_urlsafe(32)


def hash_oauth_binding(binding: str) -> str:
    """
    The stored form of the BFF's per-browser OAuth binding value
    (REQ-SEC-009). The value itself is a random cookie secret; only its
    SHA-256 is kept, so a database read alone cannot complete a sign-in.
    """
    return hashlib.sha256(binding.encode("utf-8")).hexdigest()


def pkce_challenge(code_verifier: str) -> str:
    """The S256 code challenge for a PKCE code verifier (RFC 7636, 4.2)."""
    digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
