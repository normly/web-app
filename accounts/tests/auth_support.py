# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Test helpers around the registration flow."""


def register_and_sign_in(client, payload: dict):
    """
    Register, then sign in with the same password: the state a registration
    left before it stopped issuing a session (REQ-SEC-006). Returns the login
    response, whose body has the session token and the account.
    """
    registered = client.post("/v1/accounts/register", json=payload)
    assert registered.status_code == 200, registered.text
    return client.post(
        "/v1/accounts/login", json={"email": payload["email"], "password": payload["password"]},
    )
