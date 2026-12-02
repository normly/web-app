# accounts/tests/test_profile_input_limits.py
# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""Limits on profile input (REQ-SEC-010): avatar decoding and name fields."""

import io
import struct
import zlib

import pytest
from PIL import Image, ImageFile

from tests.auth_support import register_and_sign_in


def _authorize(client):
    response = register_and_sign_in(
        client, {"email": "limits@example.de", "password": "correct horse stable"}
    )
    return {"Authorization": f"Bearer {response.json()['session_token']}"}


def _chunk(kind: bytes, body: bytes) -> bytes:
    return (
        struct.pack(">I", len(body)) + kind + body
        + struct.pack(">I", zlib.crc32(kind + body))
    )


def _tiny_png_declaring(width: int, height: int) -> bytes:
    """A PNG of a few hundred bytes whose header declares width x height pixels."""
    rows = zlib.compress(b"\x00" * (width * 3 + 1), 9)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + _chunk(b"IDAT", rows) + _chunk(b"IEND", b"")
    )


def _upload(client, headers, data: bytes, name: str = "avatar.png", content_type="image/png"):
    return client.post(
        "/v1/accounts/avatar", files={"avatar": (name, data, content_type)}, headers=headers,
    )


# Pillow itself warns when it opens a header this large; the refusal follows.
@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")
@pytest.mark.parametrize("side", [10_000, 30_000])
def test_avatar_declaring_too_many_pixels_is_refused_without_decoding_it(
    client, monkeypatch, side,
):
    headers = _authorize(client)
    bomb = _tiny_png_declaring(side, side)
    assert len(bomb) < 1_000
    # Pillow allocates pixel buffers in C, out of tracemalloc's sight, so
    # "not decoded" is checked at the calls that would decode.
    decoded = []
    real_load, real_convert = ImageFile.ImageFile.load, Image.Image.convert
    monkeypatch.setattr(
        ImageFile.ImageFile, "load", lambda self: decoded.append("load") or real_load(self),
    )
    monkeypatch.setattr(
        Image.Image, "convert",
        lambda self, *a, **k: decoded.append("convert") or real_convert(self, *a, **k),
    )

    response = _upload(client, headers, bomb)

    assert response.status_code == 400
    assert response.json()["detail"] == "avatar_too_large"
    assert decoded == []
    assert client.get("/v1/accounts/avatar", headers=headers).status_code == 404


def test_avatar_at_the_pixel_limit_is_accepted(client):
    headers = _authorize(client)
    buffer = io.BytesIO()
    Image.new("RGB", (5000, 5000), (0, 128, 255)).save(buffer, format="JPEG")

    response = _upload(client, headers, buffer.getvalue(), "avatar.jpg", "image/jpeg")

    assert response.status_code == 200
    assert response.json()["has_avatar"] is True


@pytest.mark.parametrize("fmt", ["TIFF", "BMP", "GIF", "XBM"])
def test_avatar_in_a_format_outside_the_allow_list_is_refused(client, fmt):
    headers = _authorize(client)
    buffer = io.BytesIO()
    mode = "1" if fmt == "XBM" else "RGB"
    Image.new(mode, (32, 32)).save(buffer, format=fmt)

    response = _upload(client, headers, buffer.getvalue(), f"avatar.{fmt.lower()}")

    assert response.status_code == 400
    assert response.json()["detail"] == "avatar must be a JPEG, PNG, or WebP image"


@pytest.mark.parametrize("field", ["first_name", "last_name"])
def test_a_name_longer_than_100_characters_is_refused(client, field):
    headers = _authorize(client)

    too_long = client.patch("/v1/accounts/profile", json={field: "A" * 101}, headers=headers)
    at_limit = client.patch("/v1/accounts/profile", json={field: "A" * 100}, headers=headers)

    assert too_long.status_code == 400
    assert at_limit.status_code == 200
    assert at_limit.json()[field] == "A" * 100


@pytest.mark.parametrize("value", ["a\x00b", "line\nbreak", "tab\there", "bell\x07"])
def test_a_name_with_a_control_character_is_refused(client, value):
    headers = _authorize(client)

    response = client.patch("/v1/accounts/profile", json={"first_name": value}, headers=headers)

    assert response.status_code == 400
    unchanged = client.patch("/v1/accounts/profile", json={}, headers=headers)
    assert unchanged.json()["first_name"] is None


def test_a_name_with_letters_from_any_script_is_kept(client):
    headers = _authorize(client)

    response = client.patch(
        "/v1/accounts/profile", json={"first_name": "Zoë-Łucja", "last_name": "O'Brien 李"},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["first_name"] == "Zoë-Łucja"
    assert response.json()["last_name"] == "O'Brien 李"
