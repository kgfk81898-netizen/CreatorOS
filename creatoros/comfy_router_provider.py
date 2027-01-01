"""Comfy Router adapter: hosted image/video/audio/3D/text models.

All model IDs and request bodies are supplied from the model catalog/schema.
Paid submission requires explicit approval and a stable idempotency key.
"""
from __future__ import annotations

import re
from typing import Any

import httpx

from creatoros.config import settings

BASE = "https://api.comfy.org/v2"
MODEL_ID = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class ComfyRouterError(RuntimeError):
    pass


def _headers(idempotency_key: str | None = None) -> dict[str, str]:
    key = settings.comfy_router_api_key.strip()
    if not key:
        raise ComfyRouterError("Set CREATOROS_COMFY_ROUTER_API_KEY in the server environment")
    headers = {"X-API-Key": key, "Accept": "application/json"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    return headers


def _model_path(model_id: str) -> str:
    if (not isinstance(model_id, str) or not MODEL_ID.fullmatch(model_id)
            or any(part in {".", ".."} for part in model_id.split("/"))):
        raise ComfyRouterError("Model ID must use provider/model format from the Comfy Router catalog")
    provider, model = model_id.split("/", 1)
    return f"{BASE}/models/{provider}/{model}"


async def list_models(limit: int = 50, cursor: str | None = None) -> dict[str, Any]:
    params: dict[str, Any] = {"limit": max(1, min(limit, 100))}
    if cursor:
        params["cursor"] = cursor
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5), follow_redirects=False) as client:
            response = await client.get(f"{BASE}/models", params=params, headers=_headers())
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        raise ComfyRouterError(f"Comfy Router model catalog returned HTTP {exc.response.status_code}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ComfyRouterError("Comfy Router model catalog request failed") from exc


async def get_model_schema(model_id: str) -> dict[str, Any]:
    url = _model_path(model_id) + "/openapi.json"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20, connect=5), follow_redirects=False) as client:
            response = await client.get(url, headers=_headers())
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        raise ComfyRouterError(f"Comfy Router model schema returned HTTP {exc.response.status_code}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ComfyRouterError("Comfy Router model schema request failed") from exc


async def submit_model(model_id: str, payload: dict[str, Any], *, approved: bool,
                       idempotency_key: str) -> dict[str, Any]:
    if approved is not True:
        raise ComfyRouterError("Paid model submission requires explicit approval")
    if not isinstance(payload, dict) or not payload:
        raise ComfyRouterError("A non-empty model-native JSON payload is required")
    if not re.fullmatch(r"[A-Za-z0-9._:-]{8,128}", idempotency_key or ""):
        raise ComfyRouterError("Supply a stable 8-128 character Idempotency-Key; reuse it only for an exact retry")
    url = _model_path(model_id) + "/requests"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
            response = await client.post(url, json=payload, headers=_headers(idempotency_key))
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        error_type = exc.response.headers.get("X-Comfy-Error-Type", "")
        raise ComfyRouterError(f"Comfy Router submission rejected (HTTP {exc.response.status_code}, {error_type})") from exc
    except httpx.TimeoutException as exc:
        raise ComfyRouterError("Comfy Router submission timed out; reuse the same idempotency key to check for the original request") from exc
    except httpx.HTTPError as exc:
        raise ComfyRouterError("Comfy Router connection failed; submission outcome may be unknown, reuse the same idempotency key") from exc
    if not isinstance(data, dict) or not data.get("request_id"):
        raise ComfyRouterError("Comfy Router returned no request_id; inspect provider request history before retrying")
    return {"provider": "comfy_router", "model_id": model_id, **data}


async def get_request(model_id: str, request_id: str, *, collect: bool = False) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9-]{8,80}", request_id or ""):
        raise ComfyRouterError("Invalid Comfy Router request ID")
    url = _model_path(model_id) + f"/requests/{request_id}"
    if not collect:
        url += "/status"
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30, connect=5), follow_redirects=False) as client:
            response = await client.get(url, headers=_headers())
            if response.status_code == 202:
                return {"provider": "comfy_router", "model_id": model_id, "request_id": request_id,
                        "status": "IN_PROGRESS", "retry_after": response.headers.get("Retry-After")}
            response.raise_for_status()
            data = response.json()
            return {"provider": "comfy_router", "model_id": model_id, "request_id": request_id, **data}
    except httpx.HTTPStatusError as exc:
        error_type = exc.response.headers.get("X-Comfy-Error-Type", "")
        raise ComfyRouterError(f"Comfy Router request lookup failed (HTTP {exc.response.status_code}, {error_type})") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ComfyRouterError("Comfy Router request lookup failed") from exc
