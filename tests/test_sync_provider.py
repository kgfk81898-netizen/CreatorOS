import asyncio
import pytest
from creatoros.sync_provider import SyncLabsProvider, LipSyncProviderError

class Response:
    status_code = 201
    text = ""
    def json(self):
        return {"id": "12345678-1234-1234-1234-123456789abc",
                "status": "PENDING", "model": "sync-3"}

class Client:
    def __init__(self, *args, **kwargs): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *args): return False
    async def post(self, *args, **kwargs):
        self.kwargs = kwargs
        return Response()

def test_sync_create_payload_and_idempotency(monkeypatch):
    monkeypatch.setattr("creatoros.sync_provider.settings.sync_api_key", "test-key")
    monkeypatch.setattr("creatoros.sync_provider.httpx.AsyncClient", Client)
    result = asyncio.run(SyncLabsProvider().create(
        "https://example.com/a.mp4", "https://example.com/a.mp3", "sync-3", "creatoros-test-1"))
    assert result["generation_id"].startswith("12345678")
    assert result["status"] == "PENDING"

def test_sync_rejects_invalid_model_and_idempotency(monkeypatch):
    monkeypatch.setattr("creatoros.sync_provider.settings.sync_api_key", "test-key")
    provider = SyncLabsProvider()
    with pytest.raises(LipSyncProviderError, match="model"):
        asyncio.run(provider.create("https://example.com/a.mp4", "https://example.com/a.mp3", "unknown", "key"))
    with pytest.raises(LipSyncProviderError, match="idempotency"):
        asyncio.run(provider.create("https://example.com/a.mp4", "https://example.com/a.mp3", "sync-3", "bad key"))
