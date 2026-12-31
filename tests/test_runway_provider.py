import asyncio
import pytest
from creatoros.runway_provider import RunwayProvider, RunwayProviderError

class Response:
    status_code = 200
    text = ""
    def json(self):
        return {"id": "17f20503-6c24-4c16-946b-35dbbce2af2f", "status": "PENDING",
                "estimatedCost": {"credits": 25}}

class Client:
    calls = []
    def __init__(self, *args, **kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def post(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return Response()
    async def get(self, url, **kwargs):
        self.calls.append((url, kwargs))
        return Response()

def test_act_two_payload(monkeypatch):
    Client.calls = []
    monkeypatch.setattr("creatoros.runway_provider.settings.runway_api_key", "test-key")
    monkeypatch.setattr("creatoros.runway_provider.httpx.AsyncClient", Client)
    result = asyncio.run(RunwayProvider().create_character_performance(
        character_type="image", character_uri="https://example.com/character.png",
        reference_video_uri="https://example.com/actor.mp4", ratio="1280:720",
        expression_intensity=4, seed=123))
    assert result["task_id"] == "17f20503-6c24-4c16-946b-35dbbce2af2f"
    body = Client.calls[0][1]["json"]
    assert body["model"] == "act_two"
    assert body["character"]["type"] == "image"
    assert body["reference"]["type"] == "video"
    assert body["expressionIntensity"] == 4

def test_act_two_rejects_invalid_task_id(monkeypatch):
    monkeypatch.setattr("creatoros.runway_provider.settings.runway_api_key", "test-key")
    with pytest.raises(RunwayProviderError, match="Invalid"):
        asyncio.run(RunwayProvider().get_task("not-a-uuid"))
