# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

from normly_accounts.security import generate_token, hash_password, verify_password


def test_hash_password_produces_a_verifiable_but_different_string():
    hashed = hash_password("correct horse battery staple")

    assert hashed != "correct horse battery staple"
    assert verify_password("correct horse battery staple", hashed) is True


def test_verify_password_rejects_the_wrong_password():
    hashed = hash_password("correct horse battery staple")

    assert verify_password("wrong password", hashed) is False


def test_hash_password_is_salted_differently_each_time():
    first = hash_password("same password")
    second = hash_password("same password")

    assert first != second
    assert verify_password("same password", first) is True
    assert verify_password("same password", second) is True


def test_generate_token_produces_url_safe_unique_values():
    a = generate_token()
    b = generate_token()

    assert a != b
    assert len(a) >= 32
    assert all(c.isalnum() or c in "-_" for c in a)


def test_a_new_hash_names_its_scheme():
    assert hash_password("correct horse battery staple").startswith("sha256-bcrypt$")


def test_a_hash_from_before_the_scheme_still_verifies():
    import bcrypt

    legacy = bcrypt.hashpw(b"an old secret phrase", bcrypt.gensalt()).decode()

    assert verify_password("an old secret phrase", legacy) is True
    assert verify_password("other secret", legacy) is False


def test_characters_after_the_seventy_second_byte_still_count():
    password = "ä" * 40 + "tail"  # 84 bytes in UTF-8
    hashed = hash_password(password)

    assert verify_password(password, hashed) is True
    assert verify_password("ä" * 40 + "tale", hashed) is False
