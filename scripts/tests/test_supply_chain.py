# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 normly contributors

"""
Static checks on the CI workflows, compose.yaml and .env.example (REQ-SEC-013):
pinned actions and images, per-service variables, container hardening and no
example passwords. Pure file parsing: no Docker, no network.
"""

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
COMPOSE = yaml.safe_load((ROOT / "compose.yaml").read_text())
SERVICES = COMPOSE["services"]

VAR = re.compile(r"NORMLY_[A-Z0-9_]*[A-Z0-9]")


def env_names(service: str) -> set[str]:
    """Variable names a service receives (list or mapping form of `environment`)."""
    env = SERVICES[service].get("environment") or {}
    if isinstance(env, dict):
        return set(env)
    return {entry.split("=", 1)[0] for entry in env}


def env_references(service: str) -> set[str]:
    """Every NORMLY_* name a service's environment names or interpolates."""
    return set(VAR.findall(yaml.safe_dump(SERVICES[service].get("environment") or {})))


def vars_read_in(*paths: str) -> set[str]:
    found: set[str] = set()
    for rel in paths:
        path = ROOT / rel
        for source in [path] if path.is_file() else path.rglob("*.py"):
            found |= set(VAR.findall(source.read_text()))
    # A prefix such as "NORMLY_LLM_BUDGET_" builds names at runtime; the full
    # names are found on their own.
    return {name for name in found if not any(other.startswith(name + "_") for other in found)}


# Set by `ENV` in docker/python.Dockerfile; they describe the image, not the instance.
IMAGE_VARS = set(VAR.findall(
    "\n".join(line for line in (ROOT / "docker/python.Dockerfile").read_text().splitlines()
              if not line.lstrip().startswith("#"))
))
# Mail footer and link texts rendered by core for every service that sends mail.
MAIL_VARS = vars_read_in("core/src/normly_core/notifications")


# --- Actions ----------------------------------------------------------------

USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)(.*)$")


def all_uses():
    for workflow in WORKFLOWS:
        for number, line in enumerate(workflow.read_text().splitlines(), 1):
            match = USES.match(line)
            if match:
                yield f"{workflow.name}:{number}", match.group(1), match.group(2)


def test_workflows_reference_actions():
    assert list(all_uses()), "no `uses:` found; the parser is broken"


@pytest.mark.parametrize("where,ref,rest", list(all_uses()), ids=lambda v: str(v))
def test_actions_are_pinned_to_a_commit_sha_with_a_version_comment(where, ref, rest):
    if ref.startswith("./"):
        return
    assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), f"{where}: {ref} is not pinned to a commit SHA"
    assert re.search(r"#\s*v\d+\.\d+\.\d+", rest), f"{where}: add the version as a comment, e.g. # v1.2.3"


def test_dependabot_updates_actions_and_compose_images():
    config = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())
    ecosystems = {update["package-ecosystem"] for update in config["updates"]}
    assert {"github-actions", "docker-compose"} <= ecosystems


# --- Images -----------------------------------------------------------------

def test_third_party_images_are_pinned_by_digest():
    for name, service in SERVICES.items():
        image = service.get("image", "")
        if image.startswith("ghcr.io/normly/"):
            continue  # our own images: tag chosen by NORMLY_IMAGE_TAG, verified by normly-deploy
        assert re.fullmatch(r"[\w./-]+:[\w.-]+@sha256:[0-9a-f]{64}", image), (
            f"{name}: {image!r} needs an exact tag and a digest (image:tag@sha256:...)"
        )


# --- Variables per service --------------------------------------------------

def test_no_service_receives_the_whole_env_file():
    for name, service in SERVICES.items():
        assert "env_file" not in service, f"{name}: list the variables it needs under environment:"


# What each service's code reads. Image variables come from the Dockerfile.
NEEDS = {
    "api": vars_read_in("api/src"),
    "accounts": vars_read_in("accounts/src") | MAIL_VARS,
    "chat": vars_read_in("chat/src") | MAIL_VARS,
    "migrate": vars_read_in("core/src/normly_core/migrate.py"),
    "kb-import": vars_read_in("core/src/normly_core/exchange") | {"NORMLY_DATABASE_URL"},
    "pipeline": vars_read_in("core/src"),
}


@pytest.mark.parametrize("service", sorted(NEEDS))
def test_service_receives_every_variable_its_code_reads(service):
    needed = NEEDS[service] - IMAGE_VARS
    assert needed, f"found no variables for {service}; the scan is broken"
    missing = needed - env_names(service)
    assert not missing, f"{service} reads {sorted(missing)} but compose.yaml does not pass them"


SECRETS = {
    "NORMLY_DATABASE_URL": {
        "migrate", "api", "accounts", "chat", "pipeline", "kb-import",
        # Same name in the document API's code, other value: see
        # test_the_document_api_never_receives_the_application_database.
        "retrieval-migrate", "retrieval", "retrieval-import",
    },
    "NORMLY_KNOWLEDGE_DATABASE_URL": {"retrieval-migrate", "retrieval", "retrieval-import"},
    "NORMLY_BUNDLED_POSTGRES_PASSWORD": {"postgres"},
    "NORMLY_SMTP_PASSWORD": {"accounts", "chat", "pipeline"},
    "NORMLY_GOOGLE_CLIENT_SECRET": {"accounts"},
    "NORMLY_LLM_API_KEY": {"chat"},
}


@pytest.mark.parametrize("secret", sorted(SECRETS))
def test_secrets_reach_only_the_services_that_use_them(secret):
    holders = {name for name in SERVICES if secret in env_references(name)}
    assert holders <= SECRETS[secret], f"{secret} also reaches {sorted(holders - SECRETS[secret])}"


RETRIEVAL = ("retrieval-migrate", "retrieval", "retrieval-import")


@pytest.mark.parametrize("service", RETRIEVAL)
def test_the_document_api_never_receives_the_application_database(service):
    assert SERVICES[service]["environment"]["NORMLY_DATABASE_URL"] == "${NORMLY_KNOWLEDGE_DATABASE_URL:-}"


def test_the_document_api_is_one_fixed_version_and_has_no_public_port():
    images = {SERVICES[name]["image"] for name in RETRIEVAL}
    assert len(images) == 1
    assert re.fullmatch(
        r"ghcr\.io/normly/document-index-builder/retrieval:\d+\.\d+\.\d+", images.pop()
    )
    assert not any("ports" in SERVICES[name] for name in RETRIEVAL)


def test_frontend_and_chat_use_the_bundled_api_unless_told_otherwise():
    default = "${NORMLY_DOCUMENT_API_URL:-http://api:8000}"
    assert SERVICES["frontend"]["environment"]["NORMLY_API_BASE_URL"] == default
    assert f"NORMLY_API_BASE_URL={default}" in SERVICES["chat"]["environment"]


def test_the_mounted_knowledge_base_key_ships_with_the_release():
    key = "core/src/normly_core/exchange/keys/kb-signing.pub.pem"
    assert SERVICES["retrieval-import"]["volumes"] == [
        "${NORMLY_KB_PUBLIC_KEY_FILE:-./" + key + "}:/kb-key.pem:ro"
    ]
    assert f"{key} /app/deploy/{key}" in (ROOT / "docker/python.Dockerfile").read_text()


# --- Container hardening ----------------------------------------------------

# Capabilities a service may add back after cap_drop: ALL, with the reason.
CAP_ADD = {
    # The postgres entrypoint starts as root, fixes data-directory ownership
    # and switches to the postgres user with gosu.
    "postgres": {"CHOWN", "DAC_OVERRIDE", "FOWNER", "SETGID", "SETUID"},
}

# Services with a lower CPU weight instead of a hard cap (reason in compose.yaml).
CPU_WEIGHT_ONLY = {"ollama"}


@pytest.mark.parametrize("service", sorted(SERVICES))
def test_every_service_is_hardened_and_limited(service):
    config = SERVICES[service]
    assert "no-new-privileges:true" in config.get("security_opt", []), service
    assert config.get("cap_drop") == ["ALL"], service
    assert set(config.get("cap_add", [])) <= CAP_ADD.get(service, set()), service
    for limit in ("mem_limit", "pids_limit"):
        assert config.get(limit), f"{service}: set {limit}"
    if service in CPU_WEIGHT_ONLY:
        assert config.get("cpu_shares"), f"{service}: set cpu_shares"
    else:
        assert config.get("cpus"), f"{service}: set cpus"


# --- Example configuration --------------------------------------------------

def test_env_example_has_no_example_password():
    text = (ROOT / ".env.example").read_text()
    assert "change-me" not in text
    assert "openssl rand -hex 32" in text
    values = dict(
        line.split("=", 1) for line in text.splitlines() if line and not line.startswith("#")
    )
    assert values["NORMLY_BUNDLED_POSTGRES_PASSWORD"] == ""
    assert "normly:@postgres" in values["NORMLY_DATABASE_URL"]
