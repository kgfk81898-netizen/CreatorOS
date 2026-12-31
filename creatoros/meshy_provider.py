"""Meshy API v2 adapter for asynchronous 3D asset generation."""
from __future__ import annotations

import os
from typing import Any

import httpx

BASE_URL = "https://api.meshy.ai"
ALLOWED_MODELS = {"latest", "meshy-7.5", "meshy-7.1", "meshy-t2.5", "meshy-t2", "meshy-t3"}


class MeshyError(RuntimeError):
    pass


def _api_key() -> str:
    key = os.getenv("CREATOROS_MESHY_API_KEY", "").strip()
    if not key:
        raise MeshyError("CREATOROS_MESHY_API_KEY is not configured on the backend")
    return key


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_api_key()}", "Content-Type": "application/json"}


async def create_text_to_3d_task(
    *,
    prompt: str,
    approved: bool,
    ai_model: str = "meshy-7.5",
    should_texture: bool = True,
    texture_model: str | None = "meshy-7",
    target_formats: list[str] | None = None,
) -> dict[str, Any]:
    """Submit a single paid Meshy task; never retries an ambiguous submission."""
    if approved is not True:
        raise MeshyError("Paid 3D generation requires explicit approval for this request")
    prompt = prompt.strip()
    if not prompt or len(prompt) > 2000:
        raise MeshyError("prompt must contain 1-2000 characters")
    if ai_model not in ALLOWED_MODELS:
        raise MeshyError("Unsupported or retired Meshy model")
    if should_texture and not texture_model:
        raise MeshyError("texture_model is required when should_texture is true")
    formats = target_formats or ["glb"]
    if not formats or len(formats) > 4 or any(x not in {"glb", "fbx", "obj", "usdz", "3mf"} for x in formats):
        raise MeshyError("target_formats must contain 1-4 supported formats")
    body: dict[str, Any] = {
        "prompt": prompt,
        "ai_model": ai_model,
        "should_texture": should_texture,
        "target_formats": formats,
    }
    if should_texture:
        body["texture_model"] = texture_model
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(45.0), follow_redirects=False) as client:
            response = await client.post(f"{BASE_URL}/openapi/v2/text-to-3d", headers=_headers(), json=body)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise MeshyError("Submission timed out; outcome is unknown. Check Meshy tasks before retrying.") from exc
    except httpx.HTTPStatusError as exc:
        raise MeshyError(f"Meshy rejected the request ({exc.response.status_code}): {exc.response.text[:500]}") from exc
    except httpx.HTTPError as exc:
        raise MeshyError(f"Meshy network error; do not blindly resubmit: {str(exc)[:300]}") from exc
    if not isinstance(data, dict) or not data.get("id"):
        raise MeshyError("Meshy returned no task id; inspect the provider account before retrying")
    return {"provider": "meshy", "task": data, "status": data.get("status", "PENDING")}


async def get_meshy_task(task_id: str) -> dict[str, Any]:
    if not task_id or len(task_id) > 100 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in task_id):
        raise MeshyError("Invalid Meshy task id")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=False) as client:
            response = await client.get(f"{BASE_URL}/openapi/v2/tasks/{task_id}", headers=_headers())
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        raise MeshyError(f"Meshy task lookup failed ({exc.response.status_code}): {exc.response.text[:400]}") from exc
    except httpx.HTTPError as exc:
        raise MeshyError(f"Meshy task lookup network error: {str(exc)[:300]}") from exc
    return {"provider": "meshy", "task": data, "status": data.get("status") if isinstance(data, dict) else None}
