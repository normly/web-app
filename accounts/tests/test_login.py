# accounts/tests/test_login.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from tests.auth_support import register_and_sign_in


def _register(client, email, password):
    return register_and_sign_in(client, {"email": email, "password": password})


def test_login_with_correct_credentials_returns_a_session(client):
    _register(client, "login@example.de", "correct horse battery staple")

    response = client.post(
        "/v1/accounts/login",
        json={"email": "login@example.de", "password": "correct horse battery staple"},
    )

    assert response.status_code == 200
    assert response.json()["account"]["email"] == "login@example.de"


def test_login_with_wrong_password_returns_401(client):
    _register(client, "wrongpw@example.de", "correct horse battery staple")

    response = client.post(
        "/v1/accounts/login",
        json={"email": "wrongpw@example.de", "password": "totally wrong"},
    )

    assert response.status_code == 401


def test_login_with_unknown_email_returns_the_same_401_as_wrong_password(client):
    known_wrong = client.post(
        "/v1/accounts/login",
        json={"email": "doesnotexist@example.de", "password": "irrelevant"},
    )

    assert known_wrong.status_code == 401
    assert known_wrong.json() == {"detail": "invalid email or password"}


def test_logout_revokes_the_session(client):
    _register(client, "logout@example.de", "correct horse battery staple")
    token = client.post(
        "/v1/accounts/login",
        json={"email": "logout@example.de", "password": "correct horse battery staple"},
    ).json()["session_token"]

    logout = client.post("/v1/accounts/logout", json={"session_token": token})
    assert logout.status_code == 200

    session_check = client.get(
        "/v1/accounts/session", headers={"Authorization": f"Bearer {token}"}
    )
    assert session_check.status_code == 401


def test_login_accepts_the_address_in_any_spelling(client):
    _register(client, "Spelled@Example.de", "correct horse battery staple")

    response = client.post(
        "/v1/accounts/login",
        json={"email": " SPELLED@example.DE", "password": "correct horse battery staple"},
    )

    assert response.status_code == 200
    assert response.json()["account"]["email"] == "spelled@example.de"


def _spy_on_password_checks(monkeypatch) -> list[str]:
    import normly_accounts.routers.login as login_module

    checked: list[str] = []
    real = login_module.verify_password

    def spy(password, password_hash):
        checked.append(password_hash)
        return real(password, password_hash)

    monkeypatch.setattr(login_module, "verify_password", spy)
    return checked


def test_an_unknown_address_costs_a_password_check_like_a_known_one(client, monkeypatch):
    # Without it, the missing bcrypt round makes unknown addresses answer
    # measurably faster: an enumeration oracle despite the identical 401.
    checked = _spy_on_password_checks(monkeypatch)

    response = client.post(
        "/v1/accounts/login", json={"email": "ghost@example.de", "password": "irrelevant"},
    )

    assert response.status_code == 401
    assert len(checked) == 1 and checked[0].startswith("sha256-bcrypt$")


def test_an_account_without_a_password_costs_a_password_check_too(client, db_session, monkeypatch):
    from normly_core.graph.postgres.repositories import PostgresAccountRepository

    PostgresAccountRepository(db_session).create_account(
        email="google-only-login@example.de", password_hash=None,
    )
    checked = _spy_on_password_checks(monkeypatch)

    response = client.post(
        "/v1/accounts/login",
        json={"email": "google-only-login@example.de", "password": "irrelevant"},
    )

    assert response.status_code == 401
    assert len(checked) == 1
