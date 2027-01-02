"""MiniMax H3 asynchronous video generation adapter.

Official API contract:
- POST https://api.minimax.io/v2/video_generation
- GET  https://api.minimax.io/v2/query/video_generation/{task_id}

This adapter submits and polls only. The caller must persist task_id before
polling, archive the final URL before it expires, and never resubmit after an
ambiguous network outcome.
"""
from __future__ import annotations

from typing import Any

import httpx

from creatoros.config import settings

BASE_URL = "https://api.minimax.io"


class MiniMaxNotConfigured(RuntimeError):
    pass


class MiniMaxRejected(RuntimeError):
    """The API returned a definite non-2xx response before task acceptance."""

    def __init__(self, message: str, *, status_code: int):
        super().__init__(message)
        self.status_code = status_code


def build_h3_payload(
    prompt: str,
    *,
    model: str = "MiniMax-H3-Lite",
    resolution: str = "480P",
    duration: int = 5,
    ratio: str = "16:9",
    generate_audio: bool = False,
    callback_url: str | None = None,
    first_frame_image: str | None = None,
    reference_images: list[str] | None = None,
) -> dict[str, Any]:
    if not prompt.strip():
        raise ValueError("prompt must not be empty")

    supported = {
        "MiniMax-H3": ({"480P", "768P", "2K"}, 4, 15),
        "MiniMax-H3-Highspeed": ({"480P", "768P"}, 4, 15),
        "MiniMax-H3-Lite": ({"480P", "768P"}, 4, 15),
        "MiniMax-H3-Max": ({"480P", "768P", "1080P"}, 5, 15),
        "MiniMax-H3-Max-Turbo": ({"480P", "768P", "1080P"}, 5, 15),
        "MiniMax-H3-MG": ({"768P", "2K"}, 4, 15),
        "MiniMax-H3-NC": ({"480P", "768P"}, 4, 15),
    }
    if model not in supported:
        raise ValueError(f"Unsupported MiniMax H3 model: {model}")
    resolutions, min_duration, max_duration = supported[model]
    if resolution not in resolutions:
        raise ValueError(f"{model} does not support {resolution}")
    if not min_duration <= duration <= max_duration:
        raise ValueError(
            f"{model} duration must be between {min_duration} and {max_duration}s"
        )
    if ratio not in {"21:9", "16:9", "4:3", "1:1", "3:4", "9:16"}:
        raise ValueError("Text-to-video requires a supported explicit aspect ratio")
    if callback_url and not callback_url.startswith("https://"):
        raise ValueError("callback_url must use HTTPS")

    from urllib.parse import urlparse
    refs = list(reference_images or [])
    if first_frame_image and refs:
        raise ValueError("MiniMax H3 first-frame mode cannot be combined with reference images")
    if len(refs) > 9:
        raise ValueError("MiniMax H3 accepts at most 9 reference images")
    for image_url in ([first_frame_image] if first_frame_image else []) + refs:
        parsed = urlparse(image_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("MiniMax H3 image references must be public HTTPS URLs")
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    if first_frame_image:
        content.append({"type": "image_url", "image_url": first_frame_image, "role": "first_frame"})
    else:
        content.extend({"type": "image_url", "image_url": url, "role": "reference_image"} for url in refs)
    payload: dict[str, Any] = {
        "model": model,
        "content": content,
        "resolution": resolution,
        "duration": duration,
        "ratio": "adaptive" if first_frame_image else ratio,
        "generate_audio": generate_audio,
        "response_format": "task",
    }
    if callback_url:
        payload["callback_url"] = callback_url
    return payload


def normalize_h3_task(data: dict[str, Any]) -> dict[str, Any]:
    task = data.get("task", data)
    raw_status = str(task.get("status", "unknown")).lower()
    status_map = {
        "queued": "submitted",
        "running": "running",
        "succeeded": "succeeded",
        "failed": "failed",
        "cancelled": "failed",
        "expired": "failed",
    }
    status = status_map.get(raw_status, "unknown")
    content = task.get("content") or {}
    media_url = content.get("url") or content.get("video_url")
    if status == "succeeded" and not media_url:
        status = "unknown"
    return {
        "provider": "minimax",
        "provider_task_id": task.get("id") or task.get("task_id"),
        "status": status,
        "media_url": media_url,
        "failure_code": task.get("error_code") or (task.get("error") or {}).get("code") or task.get("base_resp", {}).get("status_code"),
        "failure_message": task.get("error_message") or (task.get("error") or {}).get("message") or task.get("base_resp", {}).get("status_msg"),
        "model": task.get("model"),
        "resolution": task.get("resolution"),
        "duration": task.get("duration"),
        "usage": task.get("usage"),
    }


class MiniMaxH3Provider:
    def __init__(self, api_key: str | None = None, *, timeout_seconds: float = 60):
        self.api_key = api_key or settings.minimax_api_key
        if not self.api_key:
            raise MiniMaxNotConfigured("Set CREATOROS_MINIMAX_API_KEY on the backend")
        self.timeout_seconds = timeout_seconds
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

    async def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        # Do not catch httpx transport/timeouts here: the caller must classify
        # them as outcome_unknown because the remote service may have accepted
        # the task before the connection was lost.
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(
                f"{BASE_URL}/v2/video_generation",
                headers=self.headers,
                json=payload,
            )
        if response.status_code >= 400:
            raise MiniMaxRejected(
                f"MiniMax rejected request ({response.status_code}): {response.text[:500]}",
                status_code=response.status_code,
            )
        data = response.json()
        task_id = data.get("task_id")
        if not task_id:
            raise RuntimeError("MiniMax accepted response without task_id; reconcile before retry")
        return {
            "provider": "minimax",
            "provider_task_id": str(task_id),
            "status": "submitted",
            "status_url": f"{BASE_URL}/v2/query/video_generation/{task_id}",
        }

    async def status(self, task_id: str) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.get(
                f"{BASE_URL}/v2/query/video_generation/{task_id}",
                headers=self.headers,
            )
            response.raise_for_status()
            return normalize_h3_task(response.json())


class MiniMaxHailuoProvider:
    """MiniMax Hailuo 2.3 adapter using the documented v1 task API."""

    def __init__(self, api_key: str | None = None, *, timeout_seconds: float = 60):
        self.api_key = api_key or settings.minimax_api_key
        if not self.api_key:
            raise MiniMaxNotConfigured("Set CREATOROS_MINIMAX_API_KEY on the backend")
        self.timeout_seconds = timeout_seconds
        self.headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    @staticmethod
    def build_payload(
        prompt: str, duration_seconds: int, resolution: str = "768P",
        first_frame_image: str | None = None,
    ) -> dict[str, Any]:
        from urllib.parse import urlparse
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
        payload = {
            "model": "MiniMax-Hailuo-2.3",
            "prompt": prompt,
            "duration": duration_seconds,
            "resolution": resolution,
            "prompt_optimizer": True,
        }
        if first_frame_image:
            parsed = urlparse(first_frame_image)
            if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
                raise ValueError("MiniMax first-frame reference must be a public HTTPS URL")
            payload["first_frame_image"] = first_frame_image
        return payload

    async def submit(self, payload: dict[str, Any]) -> dict[str, str]:
        # No retries: a timeout may happen after the provider accepted and billed the task.
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.post(f"{BASE_URL}/v1/video_generation", headers=self.headers, json=payload)
            response.raise_for_status()
            data = response.json()
        base = data.get("base_resp") or {}
        if base.get("status_code", 0) != 0:
            raise RuntimeError(f"MiniMax rejected generation: {base.get('status_msg', 'unknown error')}")
        task_id = data.get("task_id")
        if not task_id:
            raise RuntimeError("MiniMax response did not include task_id; reconcile before retry")
        return {"request_id": str(task_id), "status_url": str(task_id)}

    async def status(self, task_id: str) -> dict[str, Any]:
        if not task_id or len(task_id) > 128 or not task_id.isdigit():
            raise ValueError("Invalid MiniMax task id")
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            response = await client.get(
                f"{BASE_URL}/v1/query/video_generation",
                headers={"Authorization": f"Bearer {self.api_key}"},
                params={"task_id": task_id},
            )
            response.raise_for_status()
            data = response.json()
            if str(data.get("status", "")).lower() == "success" and data.get("file_id"):
                file_response = await client.get(
                    f"{BASE_URL}/v1/files/retrieve",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    params={"file_id": data["file_id"]},
                )
                file_response.raise_for_status()
                data["download_url"] = (file_response.json().get("file") or {}).get("download_url")
            return data
