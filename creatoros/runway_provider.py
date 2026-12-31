"""Runway Act-Two character-performance API adapter."""
from __future__ import annotations
import re
import httpx
from creatoros.config import settings

BASE_URL = "https://api.dev.runwayml.com/v1"
API_VERSION = "2024-11-06"
TASK_ID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-4[0-9a-fA-F]{3}-[89abAB][0-9a-fA-F]{3}-[0-9a-fA-F]{12}$")

class RunwayProviderError(RuntimeError):
    pass

class RunwayProvider:
    def __init__(self):
        if not settings.runway_api_key:
            raise RunwayProviderError("Set CREATOROS_RUNWAY_API_KEY on the server")
        self.headers = {"Authorization": f"Bearer {settings.runway_api_key}",
                        "X-Runway-Version": API_VERSION, "Content-Type": "application/json"}

    async def create_character_performance(self, *, character_type: str, character_uri: str,
            reference_video_uri: str, ratio: str, expression_intensity: int,
            seed: int | None = None) -> dict:
        if character_type not in {"image", "video"}:
            raise RunwayProviderError("character_type must be image or video")
        body = {"model": "act_two",
                "character": {"type": character_type, "uri": character_uri},
                "reference": {"type": "video", "uri": reference_video_uri},
                "ratio": ratio, "expressionIntensity": expression_intensity}
        if seed is not None:
            body["seed"] = seed
        async with httpx.AsyncClient(timeout=httpx.Timeout(60, connect=15), follow_redirects=False) as client:
            response = await client.post(f"{BASE_URL}/character_performance",
                                         headers=self.headers, json=body)
        if response.status_code not in (200, 201):
            raise RunwayProviderError(f"Runway create returned HTTP {response.status_code}: {response.text[:500]}")
        data = response.json()
        if not data.get("id"):
            raise RunwayProviderError("Runway response did not include a task ID")
        return {"task_id": data["id"], "status": data.get("status", "PENDING"),
                "estimated_cost": data.get("estimatedCost")}

    async def get_task(self, task_id: str) -> dict:
        if not TASK_ID_RE.fullmatch(task_id):
            raise RunwayProviderError("Invalid Runway task ID")
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=10), follow_redirects=False) as client:
            response = await client.get(f"{BASE_URL}/tasks/{task_id}", headers=self.headers)
        if response.status_code != 200:
            raise RunwayProviderError(f"Runway task lookup returned HTTP {response.status_code}: {response.text[:500]}")
        data = response.json()
        return {"task_id": data.get("id", task_id), "status": data.get("status"),
                "output": data.get("output"), "failure": data.get("failure"),
                "failure_code": data.get("failureCode"), "created_at": data.get("createdAt"),
                "estimated_cost": data.get("estimatedCost")}
