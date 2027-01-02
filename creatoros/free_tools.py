"""Free-first public media tools.

TTS.ai anonymous Piper endpoint is limited by the provider (500 chars/request,
5,000 chars/day/IP) and is personal/non-commercial on its free tier.
Poly Haven assets are CC0; live API usage requires a descriptive User-Agent
and visible source credit in the product UI.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

TTS_BASE = "https://api.tts.ai"
POLYHAVEN_BASE = "https://api.polyhaven.com"
USER_AGENT = "CreatorOS/0.1 (https://github.com/kgfk81898-netizen/CreatorOS; free asset browser)"


class FreeToolError(RuntimeError):
    pass


async def submit_free_tts(text: str, language: str = "ar", voice: str | None = None) -> dict[str, Any]:
    if not text.strip():
        raise FreeToolError("Text is required")
    if len(text) > 500:
        raise FreeToolError("Free anonymous TTS is limited to 500 characters per request")
    payload: dict[str, Any] = {"text": text, "language": language, "model": "piper", "format": "mp3"}
    if voice:
        payload["voice"] = voice
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0), follow_redirects=False) as client:
            response = await client.post(f"{TTS_BASE}/v1/tts/", json=payload)
            if response.status_code == 429:
                raise FreeToolError("The free daily quota or concurrency limit has been reached; try again later")
            response.raise_for_status()
            data = response.json()
    except FreeToolError:
        raise
    except httpx.HTTPError as exc:
        raise FreeToolError(f"Free TTS provider request failed: {str(exc)[:250]}") from exc
    if not isinstance(data, dict) or not data.get("uuid"):
        raise FreeToolError("TTS provider returned an unexpected response")
    return {"provider": "tts.ai", "tier": "free-anonymous", "status": data.get("status", "queued"),
            "uuid": data["uuid"], "limit": {"characters_per_request": 500, "daily_characters_per_ip": 5000},
            "commercial_use": False}


async def get_free_tts_result(job_uuid: str) -> dict[str, Any]:
    if not job_uuid or len(job_uuid) > 80 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-" for ch in job_uuid):
        raise FreeToolError("Invalid TTS job UUID")
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(20.0, connect=10.0), follow_redirects=False) as client:
            response = await client.get(f"{TTS_BASE}/v1/speech/results/", params={"uuid": job_uuid})
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        raise FreeToolError(f"TTS result lookup failed: {str(exc)[:250]}") from exc
    result_url = data.get("result_url")
    if result_url:
        parsed = urlparse(result_url)
        if parsed.scheme != "https" or parsed.hostname not in {"api.tts.ai", "tts.ai"}:
            raise FreeToolError("Provider returned an untrusted audio URL")
    return {"provider": "tts.ai", "uuid": job_uuid, "status": data.get("status"),
            "audio_url": result_url, "error": data.get("error")}


async def search_polyhaven_assets(asset_type: str = "all", categories: str | None = None) -> dict[str, Any]:
    if asset_type not in {"all", "hdris", "textures", "models", "other"}:
        raise FreeToolError("asset_type must be all, hdris, textures, models or other")
    params = {"type": asset_type}
    if categories:
        params["categories"] = categories
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(30.0, connect=10.0), headers={"User-Agent": USER_AGENT}, follow_redirects=False) as client:
            response = await client.get(f"{POLYHAVEN_BASE}/assets", params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        raise FreeToolError(f"Poly Haven asset search failed: {str(exc)[:250]}") from exc
    if not isinstance(data, dict):
        raise FreeToolError("Poly Haven returned an unexpected asset catalogue")
    assets = []
    for asset_id, item in list(data.items())[:100]:
        if isinstance(item, dict):
            assets.append({"id": asset_id, "name": item.get("name"), "categories": item.get("categories"),
                           "tags": item.get("tags"), "type": item.get("type")})
    return {"provider": "Poly Haven", "license": "CC0", "attribution": "Powered by Poly Haven",
            "count": len(assets), "assets": assets}
