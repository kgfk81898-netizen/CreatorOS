"""Minimal async adapter for fal's queue API.

The endpoint is configured server-side. This module submits jobs and polls their
status/result URLs; it never assumes a particular model's output schema beyond
the queue envelope. Model-specific input/output mapping stays in the application.
"""
from typing import Any
import httpx
from creatoros.config import settings

class ProviderNotConfigured(RuntimeError):
    pass

class FalQueueProvider:
    def __init__(self):
        if not settings.fal_key or not settings.fal_video_endpoint:
            raise ProviderNotConfigured("Set CREATOROS_FAL_KEY and CREATOROS_FAL_VIDEO_ENDPOINT")
        self.endpoint = settings.fal_video_endpoint.strip("/")
        self.headers = {"Authorization": f"Key {settings.fal_key}", "Content-Type": "application/json"}

    async def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        url = f"https://queue.fal.run/{self.endpoint}"
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(url, headers=self.headers, json=payload)
            response.raise_for_status()
            data = response.json()
        if not data.get("request_id") or not data.get("status_url") or not data.get("response_url"):
            raise RuntimeError("fal queue response did not contain request_id/status_url/response_url")
        return data

    async def status(self, status_url: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(status_url, headers={"Authorization": f"Key {settings.fal_key}"})
            response.raise_for_status()
            return response.json()

    async def result(self, response_url: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(response_url, headers={"Authorization": f"Key {settings.fal_key}"})
            response.raise_for_status()
            return response.json()
