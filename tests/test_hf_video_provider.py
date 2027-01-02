import pytest

from creatoros.hf_video_provider import (
    HuggingFaceVideoError,
    configured_space,
    provider_status,
)


def test_provider_status_is_free_and_explicit_about_quota(monkeypatch):
    monkeypatch.delenv("CREATOROS_HF_VIDEO_SPACE", raising=False)
    status = provider_status()
    assert status["cost"] == 0
    assert status["space"] == "OpenKing/wan2-video-generation"
    assert status["token_configured"] is False
    assert "quota" in status["limits"].lower()


def test_space_identifier_can_be_configured(monkeypatch):
    monkeypatch.setenv("CREATOROS_HF_VIDEO_SPACE", "owner/video-space")
    assert configured_space() == "owner/video-space"


def test_space_identifier_rejects_arbitrary_urls(monkeypatch):
    monkeypatch.setenv("CREATOROS_HF_VIDEO_SPACE", "https://attacker.example")
    with pytest.raises(HuggingFaceVideoError, match="identifier"):
        configured_space()


def test_video_generation_requires_hugging_face_token(monkeypatch):
    monkeypatch.delenv("CREATOROS_HF_TOKEN", raising=False)
    monkeypatch.delenv("HF_TOKEN", raising=False)
    from creatoros.hf_video_provider import generate_video
    with pytest.raises(HuggingFaceVideoError, match="access token"):
        generate_video("A cinematic rainy street in Ottawa at night")


def test_video_generation_rejects_invalid_prompt():
    from creatoros.hf_video_provider import generate_video
    with pytest.raises(HuggingFaceVideoError, match="12 and 1,200"):
        generate_video("too short")


def test_video_generation_rejects_unbounded_preset():
    from creatoros.hf_video_provider import generate_video
    with pytest.raises(HuggingFaceVideoError, match="preset"):
        generate_video("A cinematic night street in Ottawa", frames=121)
