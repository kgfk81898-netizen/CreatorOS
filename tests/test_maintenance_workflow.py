import pytest

from maintenance_workflows.main import _agent_request, _sandbox_request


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


def test_sandbox_request_requires_approval():
    with pytest.raises(ValueError, match="explicit approval"):
        _sandbox_request("Review repository", False, "a" * 40, "request-123")


def test_sandbox_request_requires_immutable_commit():
    with pytest.raises(ValueError, match="immutable Git commit SHA"):
        _sandbox_request("Review repository", True, "main", "request-123")


def test_sandbox_request_posts_to_authenticated_orchestrator(monkeypatch):
    import httpx

    monkeypatch.setenv("CREATOROS_SANDBOX_ORCHESTRATOR_URL", "https://sandbox.example.com")
    monkeypatch.setenv("CREATOROS_SANDBOX_ORCHESTRATOR_API_KEY", "sandbox-secret")
    response = httpx.Response(
        200,
        json={"status": "completed", "patch": "diff", "pushed": False},
        request=httpx.Request("POST", "https://sandbox.example.com/runs"),
    )

    class FakeClient:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, **kwargs):
            assert url == "https://sandbox.example.com/runs"
            assert kwargs["headers"]["Authorization"] == "Bearer sandbox-secret"
            assert kwargs["json"]["commit_sha"] == "a" * 40
            assert kwargs["json"]["request_id"] == "request-123"
            return response

    monkeypatch.setattr("maintenance_workflows.main.httpx.Client", FakeClient)
    result = _sandbox_request("Review repository", True, "a" * 40, "request-123")
    assert result["patch"] == "diff"
    assert result["pushed"] is False


def test_sandbox_request_recovers_completed_run_after_timeout(monkeypatch):
    import httpx

    monkeypatch.setenv("CREATOROS_SANDBOX_ORCHESTRATOR_URL", "https://sandbox.example.com")
    monkeypatch.setenv("CREATOROS_SANDBOX_ORCHESTRATOR_API_KEY", "sandbox-secret")
    saved_result = {"status": "completed", "patch": "saved patch", "pushed": False}
    status_response = httpx.Response(
        200,
        json={"status": "completed", "result": saved_result},
        request=httpx.Request("GET", "https://sandbox.example.com/runs/request-timeout"),
    )

    class FakeClient:
        def __init__(self, timeout, follow_redirects):
            self.timeout = timeout
            assert follow_redirects is False

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, **kwargs):
            raise httpx.ReadTimeout("client timed out")

        def get(self, url, **kwargs):
            assert url == "https://sandbox.example.com/runs/request-timeout"
            assert kwargs["headers"]["Authorization"] == "Bearer sandbox-secret"
            return status_response

    monkeypatch.setattr("maintenance_workflows.main.httpx.Client", FakeClient)
    result = _sandbox_request("Review repository", True, "a" * 40, "request-timeout")
    assert result == saved_result
