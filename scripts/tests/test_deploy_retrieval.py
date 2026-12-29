# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""The document API of document-index-builder in rollout, import and rollback (ADR-031)."""

import pytest

IMAGE = "ghcr.io/normly/document-index-builder/retrieval"
KNOWLEDGE = {"NORMLY_KNOWLEDGE_DATABASE_URL": "postgresql+psycopg://k:p@db:5432/knowledge"}
KB = "2026.10.1"  # what the fake `exchange info` reports


def _release(harness, tag, version="0.1.0"):
    folder = harness.dir / "releases" / tag
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "verified-digests").write_text("api sha256:x\n")
    (folder / "compose.yaml").write_text(
        f"x-retrieval:\n  image: {IMAGE}:{version}\n" if version else "services: {}\n"
    )


def _current(harness, tag="0.3.0", version="0.1.0"):
    harness.set_current_tag(tag)
    _release(harness, tag, version)


def _index(calls, text):
    return next(i for i, call in enumerate(calls) if text in call)


@pytest.fixture()
def shipped_compose(harness):
    """`docker cp` is faked, so let it deliver a compose file with the document API."""
    docker = harness.bin / "docker"
    docker.write_text(docker.read_text().replace(
        'case "$(basename "$0")" in',
        f'if [ "$1" = cp ]; then printf "x-r:\\n  image: {IMAGE}:0.1.0\\n" > "${{3}}compose.yaml"; fi\n'
        'case "$(basename "$0")" in', 1,
    ))


def test_deploy_leaves_the_document_api_out_without_a_knowledge_database(harness, shipped_compose):
    result = harness.run("normly-deploy", "deploy", "0.3.0")

    assert result.returncode == 0, result.stderr
    assert not any(IMAGE in call for call in harness.calls())


def test_deploy_verifies_the_document_api_against_its_own_repository(harness, shipped_compose):
    result = harness.run("normly-deploy", "deploy", "0.3.0", extra_env=KNOWLEDGE)

    assert result.returncode == 0, result.stderr
    calls = harness.calls()
    verify = _index(calls, f"{IMAGE}:0.1.0")
    assert calls[verify].startswith("cosign verify")
    assert r"normly/document-index-builder/\.github/workflows/images\.yml@refs/tags/v0\.1\.0$" in calls[verify]
    assert verify < _index(calls, f"docker pull {IMAGE}:0.1.0") < _index(calls, " up -d")
    recorded = (harness.dir / "releases" / "0.3.0" / "verified-digests").read_text()
    assert len(recorded.splitlines()) == 6


def test_deploy_reads_the_knowledge_database_from_the_env_file(harness, shipped_compose):
    (harness.dir / ".env").write_text("NORMLY_KNOWLEDGE_DATABASE_URL=postgresql://k:p@db/knowledge\n")

    assert harness.run("normly-deploy", "deploy", "0.3.0").returncode == 0
    assert any(f"docker pull {IMAGE}:0.1.0" in call for call in harness.calls())


def test_a_bad_document_api_signature_stops_the_deploy_before_any_change(harness, shipped_compose):
    _current(harness, "0.2.0", version=None)
    result = harness.run(
        "normly-deploy", "deploy", "0.3.0",
        extra_env={**KNOWLEDGE, "FAKE_COSIGN_FAIL_ON": f"{IMAGE}:0.1.0"},
    )

    assert result.returncode != 0
    assert "signature verification failed for retrieval:0.1.0" in result.stderr
    assert not any(" pull" in call or " up " in call for call in harness.calls())


def test_kb_import_fills_the_application_database_first_and_then_the_knowledge_database(harness):
    _current(harness)
    result = harness.run("normly-deploy", "kb-import", KB, extra_env=KNOWLEDGE)

    assert result.returncode == 0, result.stderr
    calls = harness.calls()
    assert _index(calls, f" kb-import {KB}") < _index(calls, f" retrieval-import {KB}")
    assert _index(calls, "cosign verify") < _index(calls, f" retrieval-import {KB}")
    assert "into both databases" in result.stdout
    assert set(harness.tags()[1:]) >= {"0.3.0"}
    assert not (harness.dir / "state" / "deploy.lock").exists()


def test_kb_import_without_a_knowledge_database_only_fills_the_application(harness):
    _current(harness)
    result = harness.run("normly-deploy", "kb-import", KB)

    assert result.returncode == 0, result.stderr
    assert any(f" kb-import {KB}" in call for call in harness.calls())
    assert not any("retrieval" in call for call in harness.calls())


@pytest.mark.parametrize("version", ["latest", "", "2026.10", "../x"])
def test_kb_import_needs_one_fixed_version(harness, version):
    _current(harness)
    result = harness.run("normly-deploy", "kb-import", version, extra_env=KNOWLEDGE)

    assert result.returncode == 2
    assert harness.calls() == []


def test_a_failed_application_import_does_not_touch_the_knowledge_database(harness):
    _current(harness)
    result = harness.run(
        "normly-deploy", "kb-import", KB,
        extra_env={**KNOWLEDGE, "FAKE_DOCKER_FAIL_ON": f" kb-import {KB}"},
    )

    assert result.returncode != 0
    assert not any("retrieval-import" in call for call in harness.calls())


def test_a_failed_knowledge_import_says_that_the_databases_differ(harness):
    _current(harness)
    result = harness.run(
        "normly-deploy", "kb-import", KB,
        extra_env={**KNOWLEDGE, "FAKE_DOCKER_FAIL_ON": f"retrieval-import {KB}"},
    )

    assert result.returncode != 0
    assert "the two databases now differ" in result.stderr


def test_kb_import_fails_when_the_databases_report_another_version(harness):
    _current(harness)
    result = harness.run("normly-deploy", "kb-import", "2026.11.1", extra_env=KNOWLEDGE)

    assert result.returncode != 0
    assert "different versions" in result.stderr


def _rollback(harness, extra_env):
    state = harness.dir / "state"
    (state / "previous_tag").write_text("0.3.0\n")
    (state / "pre_rollout_backup").write_text("20261009T100000Z-pre-0.4.0\n")
    (state / "pre_rollout_kb_version").write_text(f"{KB}\n")
    identity = harness.dir / "age.key"
    identity.write_text("AGE-SECRET-KEY-fake\n")
    return harness.run(
        "normly-deploy", "rollback", "--age-identity", str(identity), "--yes", extra_env=extra_env,
    )


def test_rollback_restores_the_knowledge_version_in_both_databases(harness):
    _current(harness, "0.4.0")
    _release(harness, "0.3.0")
    result = _rollback(harness, KNOWLEDGE)

    assert result.returncode == 0, result.stderr
    calls = harness.calls()
    assert _index(calls, "pg_restore") < _index(calls, f" retrieval-import {KB}") < _index(calls, " up -d")


def test_rollback_to_a_release_without_the_document_api_ignores_it(harness):
    _current(harness, "0.4.0")
    _release(harness, "0.3.0", version=None)
    result = _rollback(harness, KNOWLEDGE)

    assert result.returncode == 0, result.stderr
    assert not any("retrieval" in call for call in harness.calls())
