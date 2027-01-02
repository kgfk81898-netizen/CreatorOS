"""MiniMax Hailuo 2.3 video-generation adapter.

Uses the documented asynchronous Video Generation API. No automatic retry is
performed after submission because a timed-out request may already be billable.
"""
from typing import Any
import httpx
from creatoros.config import settings

BASE_URL = "https://api.minimax.io/v1"


class MiniMaxNotConfigured(RuntimeError):
    pass


class MiniMaxVideoProvider:
    def __init__(self):
        if not settings.minimax_api_key.strip():
            raise MiniMaxNotConfigured("Set CREATOROS_MINIMAX_API_KEY")
        self.headers = {
            "Authorization": f"Bearer {settings.minimax_api_key.strip()}",
            "Content-Type": "application/json",
        }

    @staticmethod
    def build_payload(prompt: str, duration_seconds: int, resolution: str = "768P") -> dict[str, Any]:
        prompt = prompt.strip()
        if not prompt:
            raise ValueError("A non-empty video prompt is required")
        if len(prompt) > 2000:
            raise ValueError("MiniMax Hailuo 2.3 accepts prompts up to 2000 characters")
        if duration_seconds not in (6, 10):
            raise ValueError("MiniMax Hailuo 2.3 supports 6 or 10 second clips")
        if resolution not in {"768P", "1080P"}:
            raise ValueError("Unsupported MiniMax Hailuo 2.3 resolution")
        if resolution == "1080P" and duration_seconds != 6:
            raise ValueError("MiniMax Hailuo 2.3 1080P is limited to 6 seconds")
        return {
            "model": "MiniMax-Hailuo-2.3",
            "prompt": prompt,
            "duration": duration_seconds,
            "resolution": resolution,
            "prompt_optimizer": True,
        }

    async def submit(self, payload: dict[str, Any]) -> dict[str, str]:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(
                f"{BASE_URL}/video_generation", headers=self.headers, json=payload
            )
            response.raise_for_status()
            data = response.json()
        base = data.get("base_resp") or {}
        if base.get("status_code", 0) != 0:
            raise RuntimeError(f"MiniMax rejected the generation request: {base.get('status_msg', 'unknown error')}")
        task_id = data.get("task_id")
        if not task_id:
            raise RuntimeError("MiniMax response did not include task_id")
        return {"request_id": str(task_id), "status_url": str(task_id)}

    async def status(self, task_id: str) -> dict[str, Any]:
        if not task_id or len(task_id) > 128 or not task_id.isdigit():
            raise ValueError("Invalid MiniMax task id")
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(
                f"{BASE_URL}/query/video_generation",
                headers={"Authorization": self.headers["Authorization"]},
                params={"task_id": task_id},
            )
            response.raise_for_status()
            data = response.json()
            state = str(data.get("status", "")).lower()
            if state == "success" and data.get("file_id"):
                file_response = await client.get(
                    f"{BASE_URL}/files/retrieve",
                    headers={"Authorization": self.headers["Authorization"]},
                    params={"file_id": data["file_id"]},
                )
                file_response.raise_for_status()
                file_data = file_response.json()
                data["download_url"] = (file_data.get("file") or {}).get("download_url")
            return data
