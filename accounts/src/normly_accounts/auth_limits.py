# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
Limits on the sign-in and mail-sending endpoints (REQ-SEC-006).

Two kinds of key, because each alone can be dodged: an attacker rotates
addresses to guess one account's password, or rotates target accounts from
one address. Login therefore counts every attempt per client address and every
failed attempt per target address; the mail endpoints count requests per
client address and mails per recipient.

A target address is keyed whether or not an account holds it, and only by its
hash: a limit that applied to existing accounts alone would itself reveal
which addresses have one, and the counters must not become a list of them.
The hash is unsalted, which keeps it stable across replicas; it hides the
addresses from a casual look at the table, not from someone who can guess
them, and the rows expire within hours.

Counts are committed at once, before the handler does anything else: the
request's session rolls back when the handler raises, and a failed login has
to count precisely because it ends in a 401. They use the request's own
session rather than one of their own, so a request never holds two pool
connections -- one of them possibly with an account row locked -- and a busy
pool cannot run dry. Hence the rule for handlers: call the limiter first,
before any query of their own, since its commit would commit those too. The
counters live in PostgreSQL, so every replica sees the same ones.
"""

from __future__ import annotations

import hashlib
import ipaddress
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from normly_core.client_address import client_origin_address
from normly_core.graph.domain import canonical_email
from normly_core.graph.postgres.repositories import PostgresAuthRateLimitRepository

from normly_accounts.dependencies import get_session

_LOGIN_WINDOW = timedelta(minutes=15)
_HOUR = timedelta(hours=1)
# Comfortably past the longest window, so no bucket in use is removed.
_RETENTION = timedelta(hours=2)

_ENV = {
    "login_attempts_per_address": "NORMLY_AUTH_LOGIN_ATTEMPTS_PER_ADDRESS",
    "login_failures_per_account": "NORMLY_AUTH_LOGIN_FAILURES_PER_ACCOUNT",
    "registrations_per_address": "NORMLY_AUTH_REGISTRATIONS_PER_ADDRESS_HOURLY",
    "mail_requests_per_address": "NORMLY_AUTH_MAIL_REQUESTS_PER_ADDRESS_HOURLY",
    "mails_per_recipient": "NORMLY_AUTH_MAILS_PER_RECIPIENT_HOURLY",
}


@dataclass(frozen=True)
class AuthLimits:
    """Starting values, not measured ones (docs/guide/operations.md)."""

    # Login, per 15 minutes.
    login_attempts_per_address: int = 30
    login_failures_per_account: int = 10
    # Per hour.
    registrations_per_address: int = 10
    mail_requests_per_address: int = 20
    mails_per_recipient: int = 3

    @classmethod
    def from_env(cls, environ: Mapping[str, str] = os.environ) -> AuthLimits:
        """Read once at start; an invalid value fails the start, never a limit silently off."""
        values: dict[str, int] = {}
        for field in fields(cls):
            name = _ENV[field.name]
            raw = environ.get(name)
            if raw is None:
                continue
            try:
                value = int(raw)
            except ValueError:
                raise ValueError(f"{name} must be a positive integer, got {raw!r}") from None
            if value <= 0:
                raise ValueError(f"{name} must be a positive integer, got {raw!r}")
            values[field.name] = value
        return cls(**values)


def request_address(request: Request) -> str:
    """The caller's address as a limit key; an IPv6 address by its /64 prefix."""
    address = client_origin_address(
        request.headers.get("x-forwarded-for"), request.client.host if request.client else None,
    )
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return address
    if isinstance(parsed, ipaddress.IPv6Address):
        if parsed.ipv4_mapped is not None:
            return str(parsed.ipv4_mapped)
        # A single connection usually gets a whole /64; per address, it would
        # have 2^64 fresh budgets.
        return str(ipaddress.IPv6Network((parsed, 64), strict=False))
    return str(parsed)


def _address_key(email: str) -> str:
    return hashlib.sha256(canonical_email(email).encode("utf-8")).hexdigest()


def _window_start(now: datetime, length: timedelta) -> datetime:
    seconds = int(length.total_seconds())
    return datetime.fromtimestamp(int(now.timestamp()) // seconds * seconds, tz=timezone.utc)


def _too_many() -> HTTPException:
    return HTTPException(status_code=429, detail="too_many_attempts")


@dataclass(frozen=True)
class LoginAttempt:
    """A counted failure, taken back by `succeeded` when the password was right."""

    _repository: PostgresAuthRateLimitRepository
    _key: str
    _window_start: datetime

    def succeeded(self) -> None:
        # Not committed here: it becomes durable with the new session, so a
        # sign-in that fails after all (a blocked account) still counts.
        self._repository.release(key=self._key, window_start=self._window_start)


class AuthRateLimiter:
    """Call before any other query of the request (see the module docstring)."""

    def __init__(
        self, limits: AuthLimits, session: Session, address: str,
        now: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ):
        self._limits = limits
        self._session = session
        self._repository = PostgresAuthRateLimitRepository(session)
        self._address = address
        self._now = now

    def _record(self, key: str, window: timedelta) -> tuple[int, datetime]:
        now = self._now()
        start = _window_start(now, window)
        count = self._repository.record(key=key, window_start=start)
        self._repository.delete_buckets_before(now - _RETENTION)
        self._session.commit()
        return count, start

    def begin_login(self, email: str) -> LoginAttempt:
        """Counts a login attempt; 429 when the caller or the target address is over its limit."""
        count, _ = self._record(f"login-address:{self._address}", _LOGIN_WINDOW)
        if count > self._limits.login_attempts_per_address:
            raise _too_many()
        # Counted up front as a failure and taken back on success: atomic, so
        # parallel guesses cannot all pass a check made before any of them failed.
        key = f"login-failure:{_address_key(email)}"
        count, start = self._record(key, _LOGIN_WINDOW)
        if count > self._limits.login_failures_per_account:
            raise _too_many()
        return LoginAttempt(self._repository, key, start)

    def check_registration(self) -> None:
        count, _ = self._record(f"register-address:{self._address}", _HOUR)
        if count > self._limits.registrations_per_address:
            raise _too_many()

    def check_mail_request(self) -> None:
        count, _ = self._record(f"mail-address:{self._address}", _HOUR)
        if count > self._limits.mail_requests_per_address:
            raise _too_many()

    def may_mail(self, recipient: str) -> bool:
        """
        Counts a mail to `recipient` and reports whether it may go out. A
        refused mail is answered like a sent one: the caller sends nothing and
        responds as usual.
        """
        count, _ = self._record(f"mail-recipient:{_address_key(recipient)}", _HOUR)
        return count <= self._limits.mails_per_recipient


def get_auth_limiter(request: Request, session: Session = Depends(get_session)) -> AuthRateLimiter:
    return AuthRateLimiter(request.app.state.auth_limits, session, request_address(request))
