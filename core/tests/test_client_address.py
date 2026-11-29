# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from normly_core.client_address import client_origin_address


def test_the_rightmost_forwarded_entry_is_the_one_the_trusted_proxy_appended():
    assert client_origin_address("6.6.6.6, 10.0.0.7", "172.18.0.5") == "10.0.0.7"


def test_a_single_forwarded_entry_is_used_with_its_spaces_trimmed():
    assert client_origin_address(" 10.0.0.7 ", "172.18.0.5") == "10.0.0.7"


def test_without_a_forwarded_header_the_peer_address_is_used():
    assert client_origin_address(None, "172.18.0.5") == "172.18.0.5"
    assert client_origin_address("", "172.18.0.5") == "172.18.0.5"


def test_without_any_address_the_result_is_unknown():
    assert client_origin_address(None, None) == "unknown"
