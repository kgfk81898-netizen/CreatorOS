"""ComfyUI local/server API adapter: queue workflows and inspect results."""
from __future__ import annotations

import json
import os
from pathlib import Path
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


def list_history_images(history_result: dict[str, Any]) -> list[dict[str, str]]:
    """Flatten ComfyUI history image outputs into safe, explicit selections."""
    history = history_result.get("history") or {}
    prompt_id = history_result.get("prompt_id")
    if not isinstance(history, dict) or not prompt_id:
        raise ComfyUIError("ComfyUI history response is malformed")
    record = history.get(prompt_id)
    if record is None and len(history) == 1:
        record = next(iter(history.values()))
    if not isinstance(record, dict):
        raise ComfyUIError("ComfyUI task has no history record")
    outputs = record.get("outputs") or {}
    found: list[dict[str, str]] = []
    for node_id, node_output in outputs.items():
        if not isinstance(node_output, dict):
            continue
        for image in node_output.get("images", []) or []:
            if not isinstance(image, dict):
                continue
            filename = image.get("filename")
            subfolder = image.get("subfolder", "")
            image_type = image.get("type", "output")
            if not isinstance(filename, str) or not filename or "/" in filename or "\\\\" in filename or filename in {".", ".."}:
                continue
            if not isinstance(subfolder, str) or subfolder.startswith("/") or "\\\\" in subfolder:
                continue
            parts = [part for part in subfolder.split("/") if part]
            if any(part in {".", ".."} for part in parts):
                continue
            if image_type not in {"output", "temp", "input"}:
                continue
            suffix = Path(filename).suffix.lower()
            if suffix not in {".png", ".jpg", ".jpeg", ".webp"}:
                continue
            found.append({"node_id": str(node_id), "filename": filename,
                          "subfolder": "/".join(parts), "type": image_type})
    return found


async def download_history_image(prompt_id: str, selection: dict[str, str],
                                 destination: "Path", max_bytes: int = 100_000_000) -> dict[str, Any]:
    """Download one image through the configured ComfyUI server's /view route."""
    from pathlib import Path
    import hashlib
    import os

    if not prompt_id or len(prompt_id) > 100 or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in prompt_id
    ):
        raise ComfyUIError("Invalid ComfyUI prompt id")
    filename = selection.get("filename", "")
    subfolder = selection.get("subfolder", "")
    image_type = selection.get("type", "output")
    if (not filename or "/" in filename or "\\\\" in filename
            or Path(filename).suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}):
        raise ComfyUIError("Invalid ComfyUI output filename")
    if (subfolder.startswith("/") or "\\\\" in subfolder
            or any(part in {".", ".."} for part in subfolder.split("/") if part)):
        raise ComfyUIError("Invalid ComfyUI output subfolder")
    if image_type not in {"output", "temp", "input"}:
        raise ComfyUIError("Invalid ComfyUI output type")
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part")
    digest = hashlib.sha256()
    size = 0
    params = {"filename": filename, "subfolder": subfolder, "type": image_type}
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(90.0, connect=15.0),
                                     follow_redirects=False) as client:
            async with client.stream("GET", f"{_base_url()}/view", params=params,
                                     headers=_headers()) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].lower()
                if content_type not in {"image/png", "image/jpeg", "image/webp", "application/octet-stream"}:
                    raise ComfyUIError(f"Unexpected ComfyUI image content type: {content_type or 'missing'}")
                declared = response.headers.get("content-length")
                if declared:
                    try:
                        if int(declared) > max_bytes:
                            raise ComfyUIError("ComfyUI image exceeds configured maximum size")
                    except ValueError as exc:
                        raise ComfyUIError("Invalid ComfyUI content-length") from exc
                with temporary.open("wb") as stream:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        size += len(chunk)
                        if size > max_bytes:
                            raise ComfyUIError("ComfyUI image exceeds configured maximum size")
                        digest.update(chunk)
                        stream.write(chunk)
        if size < 16:
            raise ComfyUIError("ComfyUI returned an unexpectedly small image")
        os.replace(temporary, destination)
        return {"path": str(destination), "size_bytes": size, "sha256": digest.hexdigest()}
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
