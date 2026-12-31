"""Optional fal queue adapter; no paid generation occurs until configured and invoked."""
import httpx
from creatoros.config import settings

class FalQueueAdapter:
    def __init__(self):
        if not settings.fal_key:
            raise RuntimeError("FAL_KEY is not configured")
        if not settings.fal_video_endpoint:
            raise RuntimeError("CREATOROS_FAL_VIDEO_ENDPOINT is not configured")
        self.endpoint = settings.fal_video_endpoint.strip("/")
        self.headers = {"Authorization": f"Key {settings.fal_key}", "Content-Type": "application/json"}

    async def submit(self, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(f"https://queue.fal.run/{self.endpoint}", headers=self.headers, json=payload)
            response.raise_for_status()
            return response.json()

    async def status(self, status_url: str) -> dict:
        if not status_url.startswith("https://queue.fal.run/"):
            raise ValueError("Untrusted fal status URL")
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(status_url, headers=self.headers)
            response.raise_for_status()
            return response.json()
