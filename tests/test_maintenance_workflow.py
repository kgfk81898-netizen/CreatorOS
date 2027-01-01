import pytest

from maintenance_workflows.main import _agent_request


def test_workflow_agent_requires_approval():
    with pytest.raises(ValueError, match="explicit approval"):
        _agent_request("Review repository", False)


def test_workflow_agent_requires_https(monkeypatch):
    monkeypatch.setenv("CREATOROS_OPENHANDS_BASE_URL", "http://agent.example.com")
    monkeypatch.setenv("CREATOROS_OPENHANDS_API_KEY", "test-key")
    with pytest.raises(ValueError, match="HTTPS"):
        _agent_request("Review repository", True)


def test_workflow_agent_requires_profile(monkeypatch):
    monkeypatch.setenv("CREATOROS_OPENHANDS_BASE_URL", "https://agent.example.com")
    monkeypatch.setenv("CREATOROS_OPENHANDS_API_KEY", "test-key")
    monkeypatch.setenv("CREATOROS_OPENHANDS_MODEL", "gpt-4o")
    with pytest.raises(ValueError, match="openhands_<profile>"):
        _agent_request("Review repository", True)
