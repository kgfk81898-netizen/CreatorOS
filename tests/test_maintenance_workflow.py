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



def test_workflow_accepts_v1_base_url_and_returns_conversation_id(monkeypatch):
    import httpx

    monkeypatch.setenv("CREATOROS_OPENHANDS_BASE_URL", "https://agent.example.com/v1")
    monkeypatch.setenv("CREATOROS_OPENHANDS_API_KEY", "test-session-key")
    monkeypatch.setenv("CREATOROS_OPENHANDS_MODEL", "openhands_maintenance")

    response = httpx.Response(
        200,
        headers={"X-OpenHands-ServerConversation-ID": "conversation-456"},
        json={"choices": [{"message": {"content": "Review complete"}}]},
        request=httpx.Request("POST", "https://agent.example.com/v1/chat/completions"),
    )

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, **kwargs):
            assert url == "https://agent.example.com/v1/chat/completions"
            assert kwargs["headers"]["Authorization"] == "Bearer test-session-key"
            return response

    monkeypatch.setattr("maintenance_workflows.main.httpx.Client", FakeClient)
    result = _agent_request("Review the repository", True)

    assert result["result"] == "Review complete"
    assert result["conversation_id"] == "conversation-456"
