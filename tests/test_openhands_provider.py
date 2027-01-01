import httpx
import pytest
from unittest.mock import AsyncMock, patch

from creatoros.config import settings
from creatoros.openhands_provider import OpenHandsError, check_openhands, run_maintenance_task


@pytest.mark.asyncio
async def test_openhands_requires_explicit_approval():
    with pytest.raises(OpenHandsError, match="explicit approval"):
        await run_maintenance_task(prompt="Review the code", approved=False)


@pytest.mark.asyncio
async def test_openhands_rejects_insecure_nonlocal_url(monkeypatch):
    monkeypatch.setattr(settings, "openhands_base_url", "http://agent.example.com")
    monkeypatch.setattr(settings, "openhands_api_key", "test-key")
    with pytest.raises(OpenHandsError, match="HTTPS"):
        await run_maintenance_task(prompt="Review the code", approved=True)


@pytest.mark.asyncio
async def test_openhands_requires_configured_profile(monkeypatch):
    monkeypatch.setattr(settings, "openhands_base_url", "https://agent.example.com")
    monkeypatch.setattr(settings, "openhands_api_key", "test-key")
    monkeypatch.setattr(settings, "openhands_model", "gpt-4o")
    with pytest.raises(OpenHandsError, match="openhands_<profile>"):
        await run_maintenance_task(prompt="Review the code", approved=True)


@pytest.mark.asyncio
async def test_openhands_submits_approved_task(monkeypatch):
    monkeypatch.setattr(settings, "openhands_base_url", "https://agent.example.com/v1")
    monkeypatch.setattr(settings, "openhands_api_key", "test-key")
    monkeypatch.setattr(settings, "openhands_model", "openhands_maintenance")
    response = httpx.Response(
        200,
        headers={"X-OpenHands-ServerConversation-ID": "conversation-123"},
        json={"choices": [{"message": {"content": "Patch prepared; tests passed."}}]},
        request=httpx.Request("POST", "https://agent.example.com/v1/chat/completions"),
    )
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    client.post.return_value = response

    with patch("creatoros.openhands_provider.httpx.AsyncClient", return_value=client):
        result = await run_maintenance_task(prompt="Review a small bug", approved=True)

    assert result["provider"] == "openhands"
    assert result["status"] == "completed"
    assert "tests passed" in result["result"]
    assert result["conversation_id"] == "conversation-123"
    client.post.assert_awaited_once()
    assert client.post.await_args.args[0] == "https://agent.example.com/v1/chat/completions"


@pytest.mark.asyncio
async def test_openhands_health_checks_configured_profile(monkeypatch):
    monkeypatch.setattr(settings, "openhands_base_url", "https://agent.example.com")
    monkeypatch.setattr(settings, "openhands_api_key", "test-key")
    monkeypatch.setattr(settings, "openhands_model", "openhands_maintenance")
    request = httpx.Request("GET", "https://agent.example.com/health")
    health = httpx.Response(200, request=request)
    models = httpx.Response(
        200,
        json={"data": [{"id": "openhands_maintenance"}]},
        request=httpx.Request("GET", "https://agent.example.com/v1/models"),
    )
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    client.get.side_effect = [health, models]

    with patch("creatoros.openhands_provider.httpx.AsyncClient", return_value=client):
        result = await check_openhands()

    assert result == {
        "provider": "openhands",
        "status": "available",
        "model": "openhands_maintenance",
    }
    assert client.get.await_count == 2


@pytest.mark.asyncio
async def test_openhands_health_fails_when_profile_is_missing(monkeypatch):
    monkeypatch.setattr(settings, "openhands_base_url", "https://agent.example.com")
    monkeypatch.setattr(settings, "openhands_api_key", "test-key")
    monkeypatch.setattr(settings, "openhands_model", "openhands_maintenance")
    health = httpx.Response(
        200,
        request=httpx.Request("GET", "https://agent.example.com/health"),
    )
    models = httpx.Response(
        200,
        json={"data": [{"id": "openhands_other"}]},
        request=httpx.Request("GET", "https://agent.example.com/v1/models"),
    )
    client = AsyncMock()
    client.__aenter__.return_value = client
    client.__aexit__.return_value = False
    client.get.side_effect = [health, models]

    with (
        patch("creatoros.openhands_provider.httpx.AsyncClient", return_value=client),
        pytest.raises(OpenHandsError, match="profile is not exposed"),
    ):
        await check_openhands()
