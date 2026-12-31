# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""REQ-SEC-006: limits on the sign-in and mail-sending endpoints."""

import uuid

import pytest

from normly_core.graph.postgres.repositories import PostgresAccountRepository

from normly_accounts.auth_limits import AuthLimits

_GENEROUS = dict(
    login_attempts_per_address=1000, login_failures_per_account=1000,
    login_failures_per_account_total=1000,
    registrations_per_address=1000, mail_requests_per_address=1000,
    mails_per_recipient=1000, mails_per_recipient_total=1000,
)


def _limit(client, **overrides):
    client.app.state.auth_limits = AuthLimits(**{**_GENEROUS, **overrides})


def _register(client, email, password="correct horse battery staple"):
    response = client.post("/v1/accounts/register", json={"email": email, "password": password})
    assert response.status_code == 200
    return response


def _account(db_session, email):
    # Directly, not through /register: its verification mail would already
    # count against the recipient's allowance.
    PostgresAccountRepository(db_session).create_account(email=email, password_hash=None)


def _login(client, email, password, address=None):
    headers = {"X-Forwarded-For": address} if address else {}
    return client.post(
        "/v1/accounts/login", json={"email": email, "password": password}, headers=headers,
    )


def test_the_attempt_after_n_failed_logins_is_refused_even_with_the_right_password(client):
    _register(client, "locked@example.de")
    _limit(client, login_failures_per_account=3)

    assert [_login(client, "locked@example.de", f"guess{i}").status_code for i in range(3)] == [401] * 3

    response = _login(client, "locked@example.de", "correct horse battery staple")
    assert response.status_code == 429
    assert response.json() == {"detail": "too_many_attempts"}


def test_the_lock_follows_the_address_in_any_spelling(client):
    _register(client, "spelling@example.de")
    _limit(client, login_failures_per_account=2)
    _login(client, "spelling@example.de", "guess1")
    _login(client, "SPELLING@example.de", "guess2")

    assert _login(client, "Spelling@Example.de", "correct horse battery staple").status_code == 429


def test_an_unknown_address_is_locked_the_same_way_so_the_lock_reveals_nothing(client):
    _limit(client, login_failures_per_account=3)

    codes = [_login(client, "nobody-here@example.de", f"guess{i}").status_code for i in range(4)]

    assert codes == [401, 401, 401, 429]


def test_successful_logins_do_not_count_as_failures(client):
    _register(client, "regular@example.de")
    _limit(client, login_failures_per_account=2)

    codes = [_login(client, "regular@example.de", "correct horse battery staple").status_code
             for _ in range(4)]

    assert codes == [200] * 4


def test_login_attempts_are_limited_per_client_address_behind_the_proxy(client):
    _limit(client, login_attempts_per_address=3)

    codes = [_login(client, f"spray{i}@example.de", "guess", "203.0.113.7").status_code
             for i in range(3)]
    # The forged left part is ignored: the proxy-appended rightmost entry counts.
    over = _login(client, "spray9@example.de", "guess", "198.51.100.1, 203.0.113.7")
    other = _login(client, "spray9@example.de", "guess", "203.0.113.8")

    assert codes == [401] * 3
    assert over.status_code == 429
    assert other.status_code == 401


def test_ipv6_callers_are_counted_per_64_bit_prefix(client):
    # One connection usually holds a whole /64: counting single addresses
    # would hand it 2^64 fresh budgets.
    _limit(client, login_attempts_per_address=2)

    first = _login(client, "v6-a@example.de", "guess", "2001:db8:1:2::1")
    second = _login(client, "v6-b@example.de", "guess", "2001:db8:1:2:ffff::9")
    over = _login(client, "v6-c@example.de", "guess", "2001:db8:1:2:abcd::42")
    other_prefix = _login(client, "v6-c@example.de", "guess", "2001:db8:1:3::1")

    assert (first.status_code, second.status_code) == (401, 401)
    assert over.status_code == 429
    assert other_prefix.status_code == 401


def test_a_reset_request_beyond_the_limit_sends_no_mail_but_answers_identically(
    client, email_sender, db_session,
):
    _account(db_session, "flooded@example.de")
    _limit(client, mails_per_recipient=2)

    responses = [
        client.post("/v1/accounts/password-reset/request", json={"email": "flooded@example.de"})
        for _ in range(3)
    ]

    assert {(r.status_code, r.text) for r in responses} == {(responses[0].status_code, responses[0].text)}
    assert responses[0].status_code == 200
    assert len(email_sender.sent) == 2


def test_the_mail_limit_is_shared_across_the_mail_sending_endpoints(
    client, email_sender, db_session,
):
    _account(db_session, "shared-cap@example.de")
    _limit(client, mails_per_recipient=2)

    client.post("/v1/accounts/password-reset/request", json={"email": "shared-cap@example.de"})
    client.post("/v1/accounts/verify-email/resend", json={"email": "shared-cap@example.de"})
    magic = client.post("/v1/accounts/magic-link/request", json={"email": "shared-cap@example.de"})

    assert magic.status_code == 200
    assert magic.json() == {"status": "if_the_request_is_valid_an_email_was_sent"}
    assert len(email_sender.sent) == 2


def test_magic_link_requests_for_a_new_address_are_capped_too(client, email_sender):
    _limit(client, mails_per_recipient=1)

    for _ in range(3):
        client.post("/v1/accounts/magic-link/request", json={"email": "fresh-cap@example.de"})

    assert len(email_sender.sent) == 1


def test_mail_requests_are_limited_per_client_address(client):
    _limit(client, mail_requests_per_address=2)
    headers = {"X-Forwarded-For": "203.0.113.20"}

    codes = [
        client.post("/v1/accounts/password-reset/request",
                    json={"email": f"target{i}@example.de"}, headers=headers).status_code
        for i in range(3)
    ]

    assert codes == [200, 200, 429]


def test_registrations_are_limited_per_client_address(client):
    _limit(client, registrations_per_address=2)
    headers = {"X-Forwarded-For": "203.0.113.30"}

    codes = [
        client.post("/v1/accounts/register", headers=headers,
                    json={"email": f"bulk{i}@example.de", "password": "correct horse stable"}).status_code
        for i in range(3)
    ]

    assert codes == [200, 200, 429]


def test_a_failed_login_counts_although_the_request_itself_rolls_back(real_client):
    # real_client runs the app's own sessions: get_session rolls back on the
    # 401, so only a count committed on its own survives into the next request.
    email = f"durable-lock-{uuid.uuid4().hex[:8]}@example.de"
    _register(real_client, email)
    _limit(real_client, login_failures_per_account=2)

    _login(real_client, email, "guess1")
    _login(real_client, email, "guess2")

    assert _login(real_client, email, "correct horse battery staple").status_code == 429


@pytest.mark.parametrize("value", ["0", "-1", "many", ""])
def test_an_invalid_limit_is_refused_at_start(value):
    with pytest.raises(ValueError):
        AuthLimits.from_env({"NORMLY_AUTH_MAILS_PER_RECIPIENT_HOURLY": value})


def test_unset_limits_take_their_defaults():
    assert AuthLimits.from_env({}) == AuthLimits()
    assert AuthLimits().login_failures_per_account_total > AuthLimits().login_failures_per_account
    assert AuthLimits().mails_per_recipient_total > AuthLimits().mails_per_recipient
    assert AuthLimits.from_env({"NORMLY_AUTH_LOGIN_FAILURES_PER_ACCOUNT": "5"}).login_failures_per_account == 5


def test_counting_needs_no_second_database_connection(db_url, monkeypatch, email_sender):
    # A limiter that counted on a connection of its own would hold two per
    # request -- one of them with the account row locked -- and run a busy
    # pool dry. With a pool of one, such a request waits for itself.
    import sqlalchemy

    import normly_accounts.main as main_module
    from fastapi.testclient import TestClient

    from normly_accounts.dependencies import get_email_sender

    real_create_engine = sqlalchemy.create_engine
    monkeypatch.setattr(
        main_module, "create_engine",
        lambda url: real_create_engine(url, pool_size=1, max_overflow=0, pool_timeout=2),
    )
    monkeypatch.setenv("NORMLY_DATABASE_URL", db_url)
    app = main_module.create_app()
    app.dependency_overrides[get_email_sender] = lambda: email_sender
    email = f"one-connection-{uuid.uuid4().hex[:8]}@example.de"

    with TestClient(app) as one_connection:
        _register(one_connection, email)
        login = _login(one_connection, email, "correct horse battery staple")
        reset = one_connection.post("/v1/accounts/password-reset/request", json={"email": email})
        resend = one_connection.post("/v1/accounts/verify-email/resend", json={"email": email})

    assert (login.status_code, reset.status_code, resend.status_code) == (200, 200, 200)


def test_failed_logins_from_one_address_do_not_lock_the_owner_out_elsewhere(client):
    _register(client, "targeted@example.de")
    _limit(client, login_failures_per_account=3)
    for i in range(3):
        _login(client, "targeted@example.de", f"guess{i}", "198.51.100.66")

    attacker = _login(client, "targeted@example.de", "correct horse battery staple", "198.51.100.66")
    owner = _login(client, "targeted@example.de", "correct horse battery staple", "203.0.113.5")

    assert attacker.status_code == 429
    assert owner.status_code == 200


def test_guessing_spread_over_many_addresses_still_meets_a_ceiling(client):
    _register(client, "spread@example.de")
    _limit(client, login_failures_per_account_total=3)
    for i in range(3):
        _login(client, "spread@example.de", "guess", f"198.51.100.{i}")

    response = _login(client, "spread@example.de", "correct horse battery staple", "198.51.100.200")

    assert response.status_code == 429


def _reset(client, email, address):
    return client.post(
        "/v1/accounts/password-reset/request", json={"email": email},
        headers={"X-Forwarded-For": address},
    )


def test_one_address_cannot_use_up_the_mails_of_a_recipient(client, email_sender, db_session):
    _account(db_session, "mail-target@example.de")
    _limit(client, mails_per_recipient=2)
    for _ in range(3):
        _reset(client, "mail-target@example.de", "198.51.100.66")

    _reset(client, "mail-target@example.de", "203.0.113.5")

    assert len(email_sender.sent) == 3


def test_mails_to_one_recipient_meet_a_ceiling_across_addresses(client, email_sender, db_session):
    _account(db_session, "mail-ceiling@example.de")
    _limit(client, mails_per_recipient_total=2)

    responses = [_reset(client, "mail-ceiling@example.de", f"198.51.100.{i}") for i in range(3)]

    assert {r.status_code for r in responses} == {200}
    assert len(email_sender.sent) == 2


def _verification_token(email_sender):
    import re

    return re.search(r"/verify-email\?token=([^&\s]+)", email_sender.sent[-1]["body"]).group(1)


def test_the_password_on_a_verification_link_cannot_be_guessed_without_end(client, email_sender):
    _register(client, "verify-guess@example.de")
    token = _verification_token(email_sender)
    _limit(client, login_failures_per_account=2)

    guesses = [
        client.post("/v1/accounts/verify-email", json={"token": token, "password": f"guess{i}"})
        for i in range(2)
    ]
    right = client.post(
        "/v1/accounts/verify-email",
        json={"token": token, "password": "correct horse battery staple"},
    )

    assert [g.status_code for g in guesses] == [401, 401]
    assert right.status_code == 429


def test_a_correct_verification_does_not_count_as_a_failure(client, email_sender):
    _register(client, "verify-ok@example.de")
    token = _verification_token(email_sender)
    _limit(client, login_failures_per_account=1)

    response = client.post(
        "/v1/accounts/verify-email",
        json={"token": token, "password": "correct horse battery staple"},
    )

    assert response.status_code == 200


def _order_of_response_and_mail(app, path: str, payload: dict) -> list[str]:
    """Drives the ASGI app directly: TestClient would wait for background work."""
    import asyncio
    import json

    from normly_accounts.dependencies import get_email_sender

    events: list[str] = []

    class _OrderSender:
        def send(self, **_):
            events.append("mail")

    app.dependency_overrides[get_email_sender] = lambda: _OrderSender()
    body = json.dumps(payload).encode()
    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST",
        "scheme": "http", "path": path, "raw_path": path.encode(), "query_string": b"",
        "root_path": "", "headers": [(b"content-type", b"application/json")],
        "client": ("203.0.113.9", 1234), "server": ("testserver", 80), "state": {},
    }

    async def receive():
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        if message["type"] == "http.response.start":
            events.append("response")

    asyncio.run(app(scope, receive, send))
    return events


@pytest.mark.parametrize("path", [
    "/v1/accounts/password-reset/request", "/v1/accounts/verify-email/resend",
    "/v1/accounts/magic-link/request", "/v1/accounts/register",
])
def test_the_mail_goes_out_after_the_response(client, db_session, path):
    # Sending only for existing accounts, inside the request, made a known
    # address answer slower by an SMTP round trip.
    _account(db_session, "timing@example.de")
    payload = {"email": "timing@example.de", "password": "correct horse battery staple"}

    assert _order_of_response_and_mail(client.app, path, payload) == ["response", "mail"]


def test_one_address_hammering_on_does_not_fill_the_total_for_everyone(client):
    _register(client, "hammered@example.de")
    _limit(client, login_failures_per_account=2, login_failures_per_account_total=5)
    for i in range(10):
        _login(client, "hammered@example.de", f"guess{i}", "198.51.100.66")

    owner = _login(client, "hammered@example.de", "correct horse battery staple", "203.0.113.5")

    assert owner.status_code == 200


def test_one_address_requesting_on_does_not_fill_the_mail_total(client, email_sender, db_session):
    _account(db_session, "mail-hammered@example.de")
    _limit(client, mails_per_recipient=1, mails_per_recipient_total=3)
    for _ in range(10):
        _reset(client, "mail-hammered@example.de", "198.51.100.66")

    _reset(client, "mail-hammered@example.de", "203.0.113.5")

    assert len(email_sender.sent) == 2
