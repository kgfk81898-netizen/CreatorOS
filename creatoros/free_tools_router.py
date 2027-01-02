"""HTTP routes for zero-cost tools; mounted by free_app.py."""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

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
        "paid_providers": "Not included in this free-tools surface.",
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
