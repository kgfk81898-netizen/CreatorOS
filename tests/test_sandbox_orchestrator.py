import tempfile
import uuid

import pytest
from fastapi import HTTPException

from sandbox_orchestrator.main import (
    RunRequest,
    _configuration,
    _check_auth,
    create_run,
    get_run,
)


def configure(monkeypatch, **overrides):
    monkeypatch.setenv(
        "CREATOROS_SANDBOX_STATE_DB",
        tempfile.gettempdir() + "/creatoros-test-" + uuid.uuid4().hex + ".sqlite3",
    )
    values = {
        "CREATOROS_SANDBOX_REPOSITORY": "https://github.com/kgfk81898-netizen/CreatorOS.git",
        "CREATOROS_OPENHANDS_IMAGE": "ghcr.io/openhands/agent-server:test@sha256:" + "a" * 64,
        "CREATOROS_DOCKER_NETWORK": "creatoros-egress",
        "CREATOROS_LLM_MODEL": "test-model",
        "CREATOROS_LLM_API_KEY": "test-llm-key",
        "CREATOROS_SANDBOX_API_KEY": "test-service-key",
    }
    values.update(overrides)
    for key, value in values.items():
        monkeypatch.setenv(key, value)


def test_sandbox_configuration_accepts_pinned_image_and_public_repo(monkeypatch):
    configure(monkeypatch)
    config = _configuration()
    assert config["repository"].endswith("/CreatorOS.git")
    assert "@sha256:" in config["image"]
    assert config["network"] == "creatoros-egress"


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("CREATOROS_SANDBOX_REPOSITORY", "https://evil.example/repo.git", "public HTTPS GitHub"),
        ("CREATOROS_OPENHANDS_IMAGE", "ghcr.io/openhands/agent-server:test@sha256:abcd", "full sha256 digest"),
        ("CREATOROS_DOCKER_NETWORK", "bridge", "dedicated"),
        ("CREATOROS_DOCKER_NETWORK", "unsafe/network", "valid dedicated"),
    ],
)
def test_sandbox_configuration_rejects_unsafe_runtime_values(monkeypatch, key, value, message):
    configure(monkeypatch, **{key: value})
    with pytest.raises(RuntimeError, match=message):
        _configuration()


def test_authentication_uses_bearer_token():
    _check_auth("Bearer test-service-key", "test-service-key")
    with pytest.raises(HTTPException) as exc:
        _check_auth("Bearer wrong", "test-service-key")
    assert exc.value.status_code == 401


def test_run_requires_explicit_approval(monkeypatch):
    configure(monkeypatch)
    payload = RunRequest(
        prompt="Review the tests",
        approved=False,
        commit_sha="a" * 40,
        request_id="request-test-001",
    )
    with pytest.raises(HTTPException) as exc:
        create_run(payload, "Bearer test-service-key")
    assert exc.value.status_code == 403


def test_run_returns_review_patch_without_pushing(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(
        "sandbox_orchestrator.main._run_openhands",
        lambda payload, config: {
            "status": "completed",
            "base_commit": payload.commit_sha,
            "patch": "diff --git a/file b/file",
            "pushed": False,
            "pull_request_created": False,
        },
    )
    payload = RunRequest(
        prompt="Fix a test",
        approved=True,
        commit_sha="b" * 40,
        request_id="request-test-002",
    )
    result = create_run(payload, "Bearer test-service-key")
    assert result["status"] == "completed"
    assert result["pushed"] is False
    assert result["pull_request_created"] is False


def test_run_rejects_duplicate_request_id(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(
        "sandbox_orchestrator.main._run_openhands",
        lambda payload, config: {"status": "completed", "pushed": False},
    )
    payload = RunRequest(
        prompt="Inspect one issue",
        approved=True,
        commit_sha="c" * 40,
        request_id="request-test-duplicate",
    )
    create_run(payload, "Bearer test-service-key")
    with pytest.raises(HTTPException) as exc:
        create_run(payload, "Bearer test-service-key")
    assert exc.value.status_code == 409


def test_run_status_is_persisted_and_authenticated(monkeypatch):
    configure(monkeypatch)
    monkeypatch.setattr(
        "sandbox_orchestrator.main._run_openhands",
        lambda payload, config: {
            "status": "completed",
            "base_commit": payload.commit_sha,
            "patch": "review patch",
            "pushed": False,
        },
    )
    payload = RunRequest(
        prompt="Review one file",
        approved=True,
        commit_sha="d" * 40,
        request_id="request-status-test",
    )
    create_run(payload, "Bearer test-service-key")
    result = get_run(payload.request_id, "Bearer test-service-key")
    assert result["status"] == "completed"
    assert result["result"]["patch"] == "review patch"
    with pytest.raises(HTTPException) as exc:
        get_run(payload.request_id, "Bearer incorrect")
    assert exc.value.status_code == 401


def test_failed_run_is_persisted_without_exposing_exception_message(monkeypatch):
    configure(monkeypatch)

    def fail(payload, config):
        raise RuntimeError("sensitive provider detail")

    monkeypatch.setattr("sandbox_orchestrator.main._run_openhands", fail)
    payload = RunRequest(
        prompt="Run a check",
        approved=True,
        commit_sha="e" * 40,
        request_id="request-failed-test",
    )
    with pytest.raises(HTTPException) as exc:
        create_run(payload, "Bearer test-service-key")
    assert exc.value.status_code == 502
    result = get_run(payload.request_id, "Bearer test-service-key")
    assert result["status"] == "failed"
    assert result["error_code"] == "RuntimeError"
    assert "sensitive" not in str(result)
