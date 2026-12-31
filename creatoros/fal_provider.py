"""Minimal async adapter for fal's queue API.

The endpoint is configured server-side. This module submits jobs and polls their
status/result URLs; it never assumes a particular model's output schema beyond
the queue envelope. Model-specific input/output mapping stays in the application.
"""
from typing import Any
from urllib.parse import urlsplit

import httpx

from creatoros.config import settings


class ProviderNotConfigured(RuntimeError):
    pass


def _validate_queue_url(value: str) -> str:
    """Accept only fal's queue host before attaching the fal API credential."""
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid fal queue URL") from exc

    if (
        parsed.scheme != "https"
        or parsed.hostname != "queue.fal.run"
        or parsed.username
        or parsed.password
        or port not in (None, 443)
        or parsed.fragment
    ):
        raise ValueError("fal queue URLs must use https://queue.fal.run on port 443")
    return value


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
        # Validate the provider-supplied URLs before they can ever be used with credentials.
        _validate_queue_url(data["status_url"])
        _validate_queue_url(data["response_url"])
        return data

    async def status(self, status_url: str) -> dict[str, Any]:
        safe_url = _validate_queue_url(status_url)
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(safe_url, headers={"Authorization": f"Key {settings.fal_key}"})
            response.raise_for_status()
            return response.json()

    async def result(self, response_url: str) -> dict[str, Any]:
        safe_url = _validate_queue_url(response_url)
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(safe_url, headers={"Authorization": f"Key {settings.fal_key}"})
            response.raise_for_status()
            return response.json()
