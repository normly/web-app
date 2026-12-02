# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""A token that cannot have been issued is refused before any lookup (REQ-SEC-010)."""

import pytest

from tests.admin_support import make_admin

_BAD_TOKENS = ["a\x00b", "a b", "x" * 257]

TOKEN_REQUESTS = [
    ("/v1/accounts/verify-email", lambda t: {"token": t, "password": "correct horse stable"}),
    ("/v1/accounts/password-reset/confirm", lambda t: {"token": t, "new_password": "correct horse stable"}),
    ("/v1/accounts/email/revert", lambda t: {"token": t}),
    ("/v1/accounts/magic-link/confirm", lambda t: {"token": t}),
    ("/v1/accounts/invitations/accept", lambda t: {"token": t}),
    ("/v1/accounts/logout", lambda t: {"session_token": t}),
    ("/v1/accounts/google/callback", lambda t: {"state": t, "binding": "b" * 43, "code": "c"}),
]


@pytest.mark.parametrize(("path", "body"), TOKEN_REQUESTS)
@pytest.mark.parametrize("token", _BAD_TOKENS)
def test_a_malformed_token_in_a_body_is_refused_with_400(client, path, body, token):
    assert client.post(path, json=body(token)).status_code == 400


@pytest.mark.parametrize("token", _BAD_TOKENS)
def test_a_malformed_email_change_token_is_refused_with_400(client, token):
    assert client.get("/v1/accounts/email/confirm", params={"token": token}).status_code == 400


def test_an_admin_search_with_a_control_character_is_refused(client, db_session):
    _, headers = make_admin(db_session)

    response = client.get("/v1/admin/users", params={"q": "a\x00b"}, headers=headers)

    assert response.status_code == 400
