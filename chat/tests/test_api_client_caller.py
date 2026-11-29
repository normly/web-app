# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
chat/ calls api/ on behalf of an end caller. api/'s rate limiter must see that
caller, not chat/'s own container address, or every chat user would share one
budget.
"""

import uuid

import httpx
import pytest
from starlette.requests import Request

from normly_chat import api_client as api_client_module
from normly_chat.api_client import ApiClient, ApiRateLimited
from normly_chat.dependencies import get_api_client

BASE_URL = "http://api.test"
_ANON_ID = "0b6f3c1e-8d4a-4f2b-9c7e-5a1d2e3f4a5b"
_OTHER_ANON_ID = "7c1d9e2a-3b4f-4a6c-8d0e-1f2a3b4c5d6e"


@pytest.fixture()
def api_response() -> dict[str, httpx.Response]:
    """What the stubbed api/ answers; a test may replace it."""
    return {"next": httpx.Response(404)}


@pytest.fixture()
def sent(monkeypatch, api_response) -> list[httpx.Request]:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return api_response["next"]

    real_client = httpx.Client

    def factory(**kwargs):
        return real_client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(api_client_module.httpx, "Client", factory)
    return requests


class _State:
    pass


def _request(headers: dict[str, str], client=("10.0.0.9", 1234)) -> Request:
    app = type("App", (), {"state": _State()})()
    app.state.api_client = ApiClient(BASE_URL)
    return Request({
        "type": "http", "method": "POST", "path": "/v1/chat", "app": app,
        "headers": [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": client,
    })


def _call_every_method(client: ApiClient) -> None:
    client.search_document("DIN", "1", "DE")
    client.get_document(uuid.uuid4(), "DE")
    client.get_validity(uuid.uuid4(), "DE")
    client.get_edges(uuid.uuid4(), "DE")


def test_every_call_carries_the_bound_callers_identity(sent):
    _call_every_method(ApiClient(BASE_URL).for_caller(anon_id=_ANON_ID, origin="1.2.3.4"))

    assert len(sent) == 4
    for request in sent:
        assert request.headers["x-normly-anon-id"] == _ANON_ID
        assert request.headers["x-forwarded-for"] == "1.2.3.4"


def test_two_chat_callers_reach_api_with_independent_identities(sent):
    first = get_api_client(_request({"X-Normly-Anon-Id": _ANON_ID, "X-Forwarded-For": "1.2.3.4"}))
    second = get_api_client(
        _request({"X-Normly-Anon-Id": _OTHER_ANON_ID, "X-Forwarded-For": "5.6.7.8"}),
    )
    first.search_document("DIN", "1", "DE")
    second.search_document("DIN", "1", "DE")

    assert [(r.headers["x-normly-anon-id"], r.headers["x-forwarded-for"]) for r in sent] == [
        (_ANON_ID, "1.2.3.4"), (_OTHER_ANON_ID, "5.6.7.8"),
    ]


def test_only_the_trusted_rightmost_address_is_forwarded(sent):
    # Everything left of our proxy's entry is caller-supplied; passing it on
    # would hand api/ a forgeable chain.
    client = get_api_client(
        _request({"X-Normly-Anon-Id": _ANON_ID, "X-Forwarded-For": "6.6.6.6, 1.2.3.4"}),
    )
    client.search_document("DIN", "1", "DE")

    assert sent[0].headers["x-forwarded-for"] == "1.2.3.4"


def test_an_anon_id_that_is_no_uuid_is_not_forwarded(sent):
    client = get_api_client(_request({"X-Normly-Anon-Id": "x" * 500, "X-Forwarded-For": "1.2.3.4"}))
    client.search_document("DIN", "1", "DE")

    assert "x-normly-anon-id" not in sent[0].headers
    assert sent[0].headers["x-forwarded-for"] == "1.2.3.4"


def test_without_forwarded_headers_the_connection_address_is_forwarded(sent):
    get_api_client(_request({})).search_document("DIN", "1", "DE")

    assert "x-normly-anon-id" not in sent[0].headers
    assert sent[0].headers["x-forwarded-for"] == "10.0.0.9"


def test_the_chat_route_calls_api_with_the_callers_identity(client, sent):
    """
    Through the real get_api_client dependency, not a fake: a router that
    reached for the shared app-state client would put every caller back into
    one api/ bucket.
    """
    response = client.post(
        "/v1/chat",
        json={"jurisdiction": "DE", "language": "de", "message": "Ist DIN EN ISO 9001 gültig?"},
        headers={"X-Normly-Anon-Id": _ANON_ID, "X-Forwarded-For": "6.6.6.6, 1.2.3.4"},
    )

    assert response.status_code == 200
    assert sent, "the structural path made no api/ call"
    for request in sent:
        assert request.headers["x-normly-anon-id"] == _ANON_ID
        assert request.headers["x-forwarded-for"] == "1.2.3.4"


def test_a_refusal_by_api_raises_with_its_retry_after(sent, api_response):
    api_response["next"] = httpx.Response(429, headers={"Retry-After": "17"})

    with pytest.raises(ApiRateLimited) as raised:
        ApiClient(BASE_URL).search_document("DIN", "1", "DE")

    assert raised.value.retry_after == 17


def test_a_refusal_by_api_is_a_429_for_the_chat_caller_not_a_503(client, sent, api_response):
    """
    api/ counts chat/'s lookups against the caller, so a refusal is the
    caller's own limit: they get 429 and when to retry, not "unavailable".
    """
    api_response["next"] = httpx.Response(429, headers={"Retry-After": "17"})

    response = client.post(
        "/v1/chat",
        json={"jurisdiction": "DE", "language": "de", "message": "Ist DIN EN ISO 9001 gültig?"},
        headers={"X-Normly-Anon-Id": _ANON_ID, "X-Forwarded-For": "1.2.3.4"},
    )

    assert response.status_code == 429
    assert response.json() == {"detail": "rate_limited"}
    assert response.headers["Retry-After"] == "17"
