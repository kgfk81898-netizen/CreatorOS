"""ComfyUI local/server API adapter: queue workflows and inspect results."""
from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlparse

import httpx


class ComfyUIError(RuntimeError):
    pass


def _base_url() -> str:
    raw = os.getenv("CREATOROS_COMFYUI_BASE_URL", "").strip().rstrip("/")
    if not raw:
        raise ComfyUIError("CREATOROS_COMFYUI_BASE_URL is not configured")
    parsed = urlparse(raw)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ComfyUIError("ComfyUI URL must use HTTP or HTTPS")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise ComfyUIError("ComfyUI URL must not embed credentials, query strings or fragments")
    if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise ComfyUIError("Remote ComfyUI servers must use HTTPS")
    return raw


def _headers() -> dict[str, str]:
    token = os.getenv("CREATOROS_COMFYUI_API_TOKEN", "").strip()
    return {"Authorization": f"Bearer {token}"} if token else {}


async def submit_workflow(workflow: dict[str, Any], *, approved: bool) -> dict[str, Any]:
    if approved is not True:
        raise ComfyUIError("Workflow execution requires explicit approval")
    if not isinstance(workflow, dict) or not workflow:
        raise ComfyUIError("workflow must be a non-empty API-format workflow object")
    try:
        size = len(json.dumps(workflow, ensure_ascii=False).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise ComfyUIError("workflow must contain JSON-compatible values") from exc
    if size > 2_000_000:
        raise ComfyUIError("workflow exceeds the 2 MB limit")
    base = _base_url()
    payload = {"prompt": workflow}
    client_id = os.getenv("CREATOROS_COMFYUI_CLIENT_ID", "").strip()
    if client_id:
        payload["client_id"] = client_id
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=False) as client:
            response = await client.post(f"{base}/prompt", json=payload, headers=_headers())
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException as exc:
        raise ComfyUIError("ComfyUI submission timed out; check its queue before retrying") from exc
    except httpx.HTTPStatusError as exc:
        raise ComfyUIError(f"ComfyUI rejected workflow ({exc.response.status_code}): {exc.response.text[:500]}") from exc
    except httpx.HTTPError as exc:
        raise ComfyUIError(f"ComfyUI connection failed; submission outcome may be unknown: {str(exc)[:300]}") from exc
    if not isinstance(data, dict) or not data.get("prompt_id"):
        raise ComfyUIError("ComfyUI returned no prompt_id; inspect the server queue before retrying")
    return {"provider": "comfyui", "prompt_id": data["prompt_id"], "queue_number": data.get("number"), "node_errors": data.get("node_errors", {})}


async def get_workflow_history(prompt_id: str) -> dict[str, Any]:
    if not prompt_id or len(prompt_id) > 100 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in prompt_id):
        raise ComfyUIError("Invalid ComfyUI prompt id")
    base = _base_url()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0), follow_redirects=False) as client:
            response = await client.get(f"{base}/history/{prompt_id}", headers=_headers())
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        raise ComfyUIError(f"ComfyUI history lookup failed ({exc.response.status_code})") from exc
    except httpx.HTTPError as exc:
        raise ComfyUIError(f"ComfyUI history lookup failed: {str(exc)[:300]}") from exc
    return {"provider": "comfyui", "prompt_id": prompt_id, "history": data}


async def get_queue() -> dict[str, Any]:
    base = _base_url()
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0), follow_redirects=False) as client:
            response = await client.get(f"{base}/queue", headers=_headers())
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        raise ComfyUIError(f"ComfyUI queue lookup failed: {str(exc)[:300]}") from exc
    return {"provider": "comfyui", "queue": data}
