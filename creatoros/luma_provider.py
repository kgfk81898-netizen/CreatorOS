"""Model-specific Luma Ray 3.2 async API adapter.

Uses the documented Luma Agents REST contract. It deliberately supports only
Ray 3.2 video generation, 5s/10s durations, and explicit frame references.
"""
from typing import Any
from uuid import UUID
import httpx
from creatoros.config import settings

BASE_URL = "https://agents.lumalabs.ai/v1"

class LumaNotConfigured(RuntimeError):
    pass

def build_ray32_payload(
    prompt: str,
    duration_seconds: int,
    aspect_ratio: str = "16:9",
    resolution: str = "1080p",
    start_frame_uri: str | None = None,
    end_frame_uri: str | None = None,
    keyframe_uris: list[str] | None = None,
    keyframe_indexes: list[int] | None = None,
) -> dict[str, Any]:
    if duration_seconds not in (5, 10):
        raise ValueError("Ray 3.2 currently supports 5s or 10s in this adapter")
    if keyframe_uris and (start_frame_uri or end_frame_uri):
        raise ValueError("Use multi-keyframes OR start/end anchors, not both")
    keyframe_uris = keyframe_uris or []
    keyframe_indexes = keyframe_indexes or []
    if len(keyframe_uris) != len(keyframe_indexes):
        raise ValueError("keyframe_uris and keyframe_indexes must have equal lengths")
    max_frame = duration_seconds * 24
    if len(keyframe_uris) > 64:
        raise ValueError("Ray 3.2 accepts at most 64 keyframes")
    if aspect_ratio not in {"9:16", "3:4", "1:1", "4:3", "16:9", "21:9"}:
        raise ValueError("Unsupported Ray 3.2 aspect ratio")
    if resolution not in {"360p", "540p", "720p", "1080p"}:
        raise ValueError("Unsupported Ray 3.2 resolution")
    if any(not uri.startswith("https://") for uri in keyframe_uris):
        raise ValueError("Keyframe URLs must use HTTPS")
    if any(uri and not uri.startswith("https://") for uri in (start_frame_uri, end_frame_uri)):
        raise ValueError("Anchor frame URLs must use HTTPS")
    if len(set(keyframe_indexes)) != len(keyframe_indexes):
        raise ValueError("keyframe_indexes must be unique")
    if any(i < 0 or i > max_frame for i in keyframe_indexes):
        raise ValueError(f"keyframe indexes must be between 0 and {max_frame}")
    if duration_seconds == 10 and (start_frame_uri or end_frame_uri):
        raise ValueError("Ray 3.2 10s requests do not support start/end anchors; use keyframes")
    video: dict[str, Any] = {"duration": f"{duration_seconds}s", "resolution": resolution}
    if keyframe_uris:
        video["keyframes"] = [{"url": uri} for uri in keyframe_uris]
        video["keyframe_indexes"] = keyframe_indexes
    else:
        if start_frame_uri:
            video["start_frame"] = {"url": start_frame_uri}
        if end_frame_uri:
            video["end_frame"] = {"url": end_frame_uri}
    return {"model": "ray-3.2", "type": "video", "prompt": prompt,
            "aspect_ratio": aspect_ratio, "video": video}

def _validated_generation_id(value: str) -> str:
    """Accept only the UUID identifiers returned by the Luma API."""
    try:
        return str(UUID(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValueError("Luma generation id must be a valid UUID") from exc


class LumaRay32Provider:
    def __init__(self):
        if not settings.luma_api_key:
            raise LumaNotConfigured("Set CREATOROS_LUMA_API_KEY")
        self.headers = {"Authorization": f"Bearer {settings.luma_api_key}",
                        "Content-Type": "application/json"}

    async def submit(self, payload: dict[str, Any]) -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(f"{BASE_URL}/generations", headers=self.headers, json=payload)
            response.raise_for_status()
            data = response.json()
        generation_id = data.get("id")
        if not generation_id:
            raise RuntimeError("Luma response did not include generation id")
        generation_id = _validated_generation_id(generation_id)
        return {"request_id": generation_id, "status_url": f"{BASE_URL}/generations/{generation_id}"}

    async def status(self, generation_id: str) -> dict[str, Any]:
        generation_id = _validated_generation_id(generation_id)
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(f"{BASE_URL}/generations/{generation_id}", headers=self.headers)
            response.raise_for_status()
            return response.json()
