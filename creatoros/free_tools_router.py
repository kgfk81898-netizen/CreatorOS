"""HTTP routes for zero-cost tools; mounted by free_app.py."""
import os
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from creatoros.config import settings

from creatoros.free_tools import (
    FreeToolError, submit_free_tts, get_free_tts_result, search_polyhaven_assets,
)

router = APIRouter(prefix="/free-tools", tags=["Free tools"])


class FreeTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    language: str = Field(default="ar", min_length=2, max_length=8)
    voice: str | None = Field(default=None, max_length=100)


@router.get("")
async def free_tools_status():
    return {
        "policy": "free-only",
        "tools": [
            {"id": "tts-ai-piper", "name": "Piper Text-to-Speech", "cost": 0,
             "limits": "500 characters/request; 5,000 characters/day/IP; provider limits apply",
             "commercial_use": False, "status": "public-free-tier"},
            {"id": "polyhaven", "name": "Poly Haven Assets", "cost": 0,
             "license": "CC0", "status": "public-api"},
            {"id": "comfyui-local", "name": "ComfyUI local", "cost": 0,
             "limits": "Uses your own connected hardware; no hosted GPU included",
             "status": "requires-local-server"},
            {"id": "ollama-local", "name": "Ollama local models", "cost": 0,
             "limits": "Uses your own connected hardware; no hosted inference included",
             "status": "requires-local-server"},
            {"id": "ffmpeg", "name": "FFmpeg", "cost": 0,
             "status": "requires-worker-installation"},
        ],
        "paid_providers": "Blocked by the free_app deployment middleware.",
    }


@router.get("/local-status")
async def local_services_status():
    """Probe only explicitly configured local service endpoints; never scans a network."""
    results = {}
    endpoints = {
        "comfyui": (settings.comfyui_base_url or os.getenv("CREATOROS_COMFYUI_BASE_URL", "")).strip().rstrip("/"),
        "ollama": (settings.ollama_base_url or os.getenv("CREATOROS_OLLAMA_BASE_URL", "")).strip().rstrip("/"),
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=2.0), follow_redirects=False) as client:
        for name, base in endpoints.items():
            if not base:
                results[name] = {"configured": False, "connected": False, "message": "Endpoint not configured"}
                continue
            parsed = urlparse(base)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                results[name] = {"configured": True, "connected": False, "message": "Invalid endpoint URL"}
                continue
            if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
                results[name] = {"configured": True, "connected": False, "message": "Remote endpoints must use HTTPS"}
                continue
            path = "/system_stats" if name == "comfyui" else "/api/tags"
            headers = {}
            if name == "comfyui" and (settings.comfyui_api_key or os.getenv("CREATOROS_COMFYUI_API_TOKEN", "") or os.getenv("CREATOROS_COMFYUI_API_KEY", "")).strip():
                headers["Authorization"] = "Bearer " + (settings.comfyui_api_key or os.getenv("CREATOROS_COMFYUI_API_TOKEN", "") or os.getenv("CREATOROS_COMFYUI_API_KEY", "")).strip()
            try:
                response = await client.get(base + path, headers=headers)
                results[name] = {"configured": True, "connected": response.is_success,
                                 "http_status": response.status_code,
                                 "message": "Connected" if response.is_success else "Service returned an error"}
            except httpx.HTTPError:
                results[name] = {"configured": True, "connected": False, "message": "Connection failed"}
    return {"mode": "free-only", "services": results,
            "note": "A connected ComfyUI server still needs compatible video models and a valid API-format workflow."}



@router.get("/comfyui/capabilities")
async def comfyui_capabilities():
    """Inspect ComfyUI's installed node types and model choices without submitting a job."""
    base = (settings.comfyui_base_url or os.getenv("CREATOROS_COMFYUI_BASE_URL", "")).strip().rstrip("/")
    if not base:
        return {"configured": False, "connected": False, "message": "ComfyUI endpoint is not configured"}
    parsed = urlparse(base)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(400, "Invalid ComfyUI endpoint URL")
    if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(400, "Remote ComfyUI endpoints must use HTTPS")
    headers = {}
    token = (settings.comfyui_api_key or os.getenv("CREATOROS_COMFYUI_API_TOKEN", "") or os.getenv("CREATOROS_COMFYUI_API_KEY", "")).strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=False) as client:
            response = await client.get(base + "/object_info", headers=headers)
            response.raise_for_status()
            nodes = response.json()
    except httpx.HTTPError:
        raise HTTPException(502, "Could not inspect ComfyUI node metadata")
    if not isinstance(nodes, dict):
        raise HTTPException(502, "ComfyUI returned invalid node metadata")
    model_fields = {"ckpt_name", "unet_name", "vae_name", "clip_name", "model_name"}
    model_choices = {}
    for node_name, node in nodes.items():
        if not isinstance(node, dict):
            continue
        required = (node.get("input") or {}).get("required") or {}
        for field_name, spec in required.items():
            if field_name in model_fields and isinstance(spec, (list, tuple)) and spec and isinstance(spec[0], list):
                choices = [str(value) for value in spec[0]]
                if choices:
                    model_choices[f"{node_name}.{field_name}"] = choices[:200]
    all_models = [model for choices in model_choices.values() for model in choices]
    lower_models = [model.lower() for model in all_models]
    video_families = {
        "wan": any("wan" in name for name in lower_models),
        "ltx": any("ltx" in name for name in lower_models),
        "hunyuan": any("hunyuan" in name for name in lower_models),
        "svd": any("svd" in name or "stable-video" in name for name in lower_models),
    }
    video_nodes = [name for name in nodes if any(token in name.lower() for token in ("video", "wan", "ltx", "hunyuan", "svd"))]
    return {
        "configured": True, "connected": True,
        "node_count": len(nodes), "video_related_nodes": video_nodes[:100],
        "model_choices": model_choices,
        "detected_video_model_families": [name for name, found in video_families.items() if found],
        "ready_for_video_generation": any(video_families.values()) and bool(video_nodes),
        "warning": "Detection is heuristic. A compatible workflow, custom nodes, VRAM and model dependencies still need validation."
    }

@router.post("/tts", status_code=202)
async def free_tts(payload: FreeTTSRequest):
    try:
        return await submit_free_tts(payload.text, payload.language, payload.voice)
    except FreeToolError as exc:
        status = 429 if "quota" in str(exc).lower() else 502
        raise HTTPException(status, str(exc))


@router.get("/tts/{job_uuid}")
async def free_tts_result(job_uuid: str):
    try:
        return await get_free_tts_result(job_uuid)
    except FreeToolError as exc:
        raise HTTPException(502, str(exc))


@router.get("/assets/polyhaven")
async def free_polyhaven_assets(asset_type: str = "all", categories: str | None = None):
    try:
        return await search_polyhaven_assets(asset_type, categories)
    except FreeToolError as exc:
        raise HTTPException(502, str(exc))
