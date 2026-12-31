"""ElevenLabs speech generation with character-level timing metadata."""
from __future__ import annotations
import base64
import binascii
import json
import re
from pathlib import Path
from typing import Any
import httpx
from creatoros.config import settings

BASE_URL = "https://api.elevenlabs.io/v1"
VOICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{5,80}$")

class SpeechProviderError(RuntimeError):
    pass

class ElevenLabsProvider:
    def __init__(self):
        if not settings.elevenlabs_api_key:
            raise SpeechProviderError("Set CREATOROS_ELEVENLABS_API_KEY on the server")
        self.headers = {"xi-api-key": settings.elevenlabs_api_key,
                        "Content-Type": "application/json"}

    async def synthesize_with_timestamps(
        self, text: str, voice_id: str, destination: Path,
        model_id: str = "eleven_multilingual_v2", seed: int | None = None,
        previous_text: str | None = None, next_text: str | None = None,
        language_code: str | None = None,
    ) -> dict[str, Any]:
        if not text.strip() or len(text) > 5000:
            raise SpeechProviderError("Dialogue text must contain 1-5000 characters")
        if not VOICE_ID_RE.fullmatch(voice_id):
            raise SpeechProviderError("Invalid ElevenLabs voice ID")
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,80}", model_id):
            raise SpeechProviderError("Invalid ElevenLabs model ID")
        payload: dict[str, Any] = {"text": text, "model_id": model_id}
        if seed is not None:
            if not 0 <= seed <= 4294967295:
                raise SpeechProviderError("Seed must be between 0 and 4294967295")
            payload["seed"] = seed
        if previous_text:
            payload["previous_text"] = previous_text[-100:]
        if next_text:
            payload["next_text"] = next_text[:100]
        if language_code:
            payload["language_code"] = language_code
        url = f"{BASE_URL}/text-to-speech/{voice_id}/with-timestamps"
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=20), follow_redirects=False) as client:
            response = await client.post(url, headers=self.headers, params={"output_format": "mp3_44100_128"}, json=payload)
            if response.status_code >= 400:
                raise SpeechProviderError(f"ElevenLabs returned HTTP {response.status_code}: {response.text[:500]}")
            data = response.json()
        encoded = data.get("audio_base64")
        if not isinstance(encoded, str) or not encoded:
            raise SpeechProviderError("ElevenLabs response did not contain audio_base64")
        try:
            audio = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error) as exc:
            raise SpeechProviderError("ElevenLabs returned invalid base64 audio") from exc
        if len(audio) < 256:
            raise SpeechProviderError("Generated audio is unexpectedly small")
        alignment = data.get("normalized_alignment") or data.get("alignment") or {}
        chars = alignment.get("characters") or []
        starts = alignment.get("character_start_times_seconds") or []
        ends = alignment.get("character_end_times_seconds") or []
        if not (len(chars) == len(starts) == len(ends)):
            raise SpeechProviderError("ElevenLabs alignment arrays have inconsistent lengths")
        if any(float(end) < float(start) for start, end in zip(starts, ends)):
            raise SpeechProviderError("ElevenLabs returned invalid character timing")
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_suffix(destination.suffix + ".part")
        try:
            temporary.write_bytes(audio)
            temporary.replace(destination)
        except Exception:
            temporary.unlink(missing_ok=True)
            raise
        alignment_path = destination.with_suffix(".alignment.json")
        alignment_path.write_text(json.dumps(alignment, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"audio_path": str(destination), "alignment_path": str(alignment_path),
                "size_bytes": len(audio), "duration_seconds": max((float(x) for x in ends), default=0.0),
                "character_count": len(chars), "alignment": alignment}
