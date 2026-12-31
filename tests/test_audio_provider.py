import asyncio
import base64
import json
import pytest
from pathlib import Path
from creatoros.audio_provider import ElevenLabsProvider, SpeechProviderError

class FakeResponse:
    status_code = 200
    text = ""
    def raise_for_status(self):
        return None
    def json(self):
        return {
            "audio_base64": base64.b64encode(b"x" * 512).decode(),
            "alignment": {
                "characters": ["H", "i"],
                "character_start_times_seconds": [0.0, 0.1],
                "character_end_times_seconds": [0.1, 0.2]
            }
        }

class FakeClient:
    def __init__(self, *args, **kwargs):
        pass
    async def __aenter__(self):
        return self
    async def __aexit__(self, *args):
        return False
    async def post(self, *args, **kwargs):
        return FakeResponse()

def test_synthesize_saves_audio_and_alignment(monkeypatch, tmp_path):
    monkeypatch.setattr("creatoros.audio_provider.settings.elevenlabs_api_key", "test-key")
    monkeypatch.setattr("creatoros.audio_provider.httpx.AsyncClient", FakeClient)
    provider = ElevenLabsProvider()
    result = asyncio.run(provider.synthesize_with_timestamps(
        "Hi", "voice_12345", tmp_path / "line.mp3", seed=7))
    assert Path(result["audio_path"]).read_bytes() == b"x" * 512
    alignment = json.loads(Path(result["alignment_path"]).read_text())
    assert alignment["characters"] == ["H", "i"]
    assert result["duration_seconds"] == 0.2

def test_rejects_invalid_voice_id_before_request(monkeypatch, tmp_path):
    monkeypatch.setattr("creatoros.audio_provider.settings.elevenlabs_api_key", "test-key")
    provider = ElevenLabsProvider()
    with pytest.raises(SpeechProviderError, match="voice ID"):
        asyncio.run(provider.synthesize_with_timestamps("Hi", "../bad", tmp_path / "line.mp3"))

def test_rejects_inconsistent_alignment(monkeypatch, tmp_path):
    class BadResponse(FakeResponse):
        def json(self):
            return {"audio_base64": base64.b64encode(b"x" * 512).decode(),
                    "alignment": {"characters": ["x"], "character_start_times_seconds": [], "character_end_times_seconds": []}}
    class BadClient(FakeClient):
        async def post(self, *args, **kwargs):
            return BadResponse()
    monkeypatch.setattr("creatoros.audio_provider.settings.elevenlabs_api_key", "test-key")
    monkeypatch.setattr("creatoros.audio_provider.httpx.AsyncClient", BadClient)
    with pytest.raises(SpeechProviderError, match="inconsistent lengths"):
        asyncio.run(ElevenLabsProvider().synthesize_with_timestamps("x", "voice_12345", tmp_path / "line.mp3"))
