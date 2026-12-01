# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

import pytest
from pydantic import BaseModel, ValidationError

from normly_core.input_validation import (
    JURISDICTIONS, Jurisdiction, JurisdictionCode, OpaqueToken, multi_line_text,
    single_line_text,
)


class _Form(BaseModel):
    name: single_line_text(10) | None = None
    note: multi_line_text(20) | None = None
    jurisdiction: Jurisdiction | None = None
    code: JurisdictionCode | None = None
    label: single_line_text(10, strip=True, min_length=1) | None = None
    token: OpaqueToken | None = None


@pytest.mark.parametrize("value", ["", "Zoë", "李 O'Brien", "A" * 10, "👩‍💻"])
def test_single_line_text_keeps_ordinary_text(value):
    assert _Form(name=value).name == value


@pytest.mark.parametrize(
    "value", ["A" * 11, "a\x00b", "a\nb", "a\tb", "a\rb", "a\x7fb", "a\x85b", "a\ud800b"],
)
def test_single_line_text_refuses_overlong_text_and_control_characters(value):
    with pytest.raises(ValidationError):
        _Form(name=value)


@pytest.mark.parametrize("value", ["line one\nline two", "a\r\nb", "col\tcol"])
def test_multi_line_text_keeps_line_breaks_and_tabs(value):
    assert _Form(note=value).note == value


@pytest.mark.parametrize("value", ["A" * 21, "a\x00b", "a\x1bb", "a\ud800b"])
def test_multi_line_text_refuses_overlong_text_and_other_control_characters(value):
    with pytest.raises(ValidationError):
        _Form(note=value)


def test_jurisdiction_accepts_every_supported_code():
    for code in JURISDICTIONS:
        assert _Form(jurisdiction=code).jurisdiction == code


@pytest.mark.parametrize("value", ["", "XX", "de", "DE ", "Q" * 30_000, "D\x00"])
def test_jurisdiction_refuses_anything_else(value):
    with pytest.raises(ValidationError):
        _Form(jurisdiction=value)


@pytest.mark.parametrize("value", ["DE", "XX"])
def test_jurisdiction_code_accepts_any_well_formed_code(value):
    assert _Form(code=value).code == value


@pytest.mark.parametrize("value", ["", "de", "DEU", "D\x00", "DE\n"])
def test_jurisdiction_code_refuses_malformed_codes(value):
    with pytest.raises(ValidationError):
        _Form(code=value)


def test_stripped_text_is_measured_after_stripping():
    assert _Form(label="   " + "a" * 10 + "  ").label == "a" * 10


@pytest.mark.parametrize("value", ["", "   ", "a" * 11, "a\x00"])
def test_stripped_text_refuses_blank_overlong_or_control_characters(value):
    with pytest.raises(ValidationError):
        _Form(label=value)


def test_an_issued_token_is_accepted():
    import secrets

    token = secrets.token_urlsafe(32)
    assert _Form(token=token).token == token


@pytest.mark.parametrize("value", ["", "a\x00b", "a b", "a" * 257, "abc%00"])
def test_anything_but_an_issued_token_format_is_refused(value):
    with pytest.raises(ValidationError):
        _Form(token=value)
