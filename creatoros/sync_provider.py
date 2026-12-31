"""Async Sync Labs lip-sync generation adapter."""
from __future__ import annotations
import re
import httpx
from creatoros.config import settings

BASE_URL = "https://api.sync.so/v2"
GENERATION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,100}$")
IDEMPOTENCY_RE = re.compile(r"^[A-Za-z0-9._~-]{1,128}$")
MODELS = {"sync-3", "lipsync-2", "lipsync-2-pro", "lipsync-1.9.0-beta", "react-1"}

class LipSyncProviderError(RuntimeError):
    pass

class SyncLabsProvider:
    def __init__(self):
        if not settings.sync_api_key:
            raise LipSyncProviderError("Set CREATOROS_SYNC_API_KEY on the server")
        self.headers = {"x-api-key": settings.sync_api_key, "Content-Type": "application/json"}

    async def create(self, video_url: str, audio_url: str, model: str,
                     idempotency_key: str) -> dict:
        if model not in MODELS:
            raise LipSyncProviderError("Unsupported Sync Labs model")
        if not IDEMPOTENCY_RE.fullmatch(idempotency_key):
            raise LipSyncProviderError("Invalid idempotency key")
        payload = {"input": [{"type": "video", "url": video_url},
                             {"type": "audio", "url": audio_url}], "model": model}
        async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=15), follow_redirects=False) as client:
            response = await client.post(f"{BASE_URL}/generate",
                headers={**self.headers, "Idempotency-Key": idempotency_key}, json=payload)
        if response.status_code not in (200, 201):
            raise LipSyncProviderError(f"Sync Labs create returned HTTP {response.status_code}: {response.text[:500]}")
        data = response.json()
        if not data.get("id"):
            raise LipSyncProviderError("Sync Labs response did not include a generation ID")
        return {"generation_id": data["id"], "status": data.get("status", "PENDING"),
                "model": data.get("model", model), "output_url": data.get("outputUrl"),
                "error": data.get("error"), "output_duration": data.get("outputDuration")}

    async def get(self, generation_id: str) -> dict:
        if not GENERATION_ID_RE.fullmatch(generation_id):
            raise LipSyncProviderError("Invalid generation ID")
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10), follow_redirects=False) as client:
            response = await client.get(f"{BASE_URL}/generate/{generation_id}", headers=self.headers)
        if response.status_code != 200:
            raise LipSyncProviderError(f"Sync Labs status returned HTTP {response.status_code}: {response.text[:500]}")
        data = response.json()
        return {"generation_id": data.get("id", generation_id), "status": data.get("status"),
                "model": data.get("model"), "output_url": data.get("outputUrl"),
                "error": data.get("error"), "error_code": data.get("errorCode"),
                "output_duration": data.get("outputDuration")}
