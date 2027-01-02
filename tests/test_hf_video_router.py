import sys
import types

import pytest
from httpx import ASGITransport, AsyncClient

from creatoros.free_app import app


@pytest.mark.asyncio
async def test_hf_video_generation_is_owner_only():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/free-tools/hf-video/generate",
            json={"prompt": "A cinematic rainy street in Ottawa at night"},
        )
    assert response.status_code == 403


def test_hf_video_provider_generates_and_validates_mp4(monkeypatch, tmp_path):
    from creatoros import hf_video_provider

    video_path = tmp_path / "clip.mp4"
    expected = b"\x00\x00\x00\x18ftypmp42" + b"x" * 256
    video_path.write_bytes(expected)

    class FakeClient:
        def __init__(self, space, token=None, verbose=False):
            assert space == "OpenKing/wan2-video-generation"
            assert token == "hf_test_token"

        def predict(self, *args, **kwargs):
            assert args[0] == "A cinematic rainy street in Ottawa at night"
            assert args[1] is None
            assert args[2:6] == (832, 512, 49, 20)
            assert kwargs["api_name"] == "/generate_video"
            return (str(video_path), "Video generated successfully")

    monkeypatch.setenv("CREATOROS_HF_TOKEN", "hf_test_token")
    monkeypatch.setitem(sys.modules, "gradio_client", types.SimpleNamespace(Client=FakeClient))
    assert hf_video_provider.generate_video("A cinematic rainy street in Ottawa at night") == expected


def test_hf_video_provider_rejects_non_mp4_result(monkeypatch, tmp_path):
    from creatoros import hf_video_provider

    bad_path = tmp_path / "not-video.bin"
    bad_path.write_bytes(b"not an mp4 file")

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def predict(self, *args, **kwargs):
            return (str(bad_path), "done")

    monkeypatch.setenv("CREATOROS_HF_TOKEN", "hf_test_token")
    monkeypatch.setitem(sys.modules, "gradio_client", types.SimpleNamespace(Client=FakeClient))
    with pytest.raises(hf_video_provider.HuggingFaceVideoError, match="valid MP4"):
        hf_video_provider.generate_video("A cinematic rainy street in Ottawa at night")
