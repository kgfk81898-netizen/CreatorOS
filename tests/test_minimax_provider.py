import pytest

from creatoros.minimax_provider import (
    build_h3_payload,
    normalize_h3_task,
)


def test_build_lite_payload_defaults_to_low_cost_silent_preview():
    payload = build_h3_payload("A cinematic night street scene")
    assert payload["model"] == "MiniMax-H3-Lite"
    assert payload["resolution"] == "480P"
    assert payload["duration"] == 5
    assert payload["ratio"] == "16:9"
    assert payload["generate_audio"] is False


def test_build_payload_rejects_unsupported_resolution():
    with pytest.raises(ValueError, match="does not support"):
        build_h3_payload(
            "A scene", model="MiniMax-H3-Lite", resolution="2K"
        )


def test_build_payload_rejects_empty_prompt_and_non_https_callback():
    with pytest.raises(ValueError):
        build_h3_payload("  ")
    with pytest.raises(ValueError, match="HTTPS"):
        build_h3_payload("A scene", callback_url="http://localhost/callback")


def test_normalize_queued_task():
    result = normalize_h3_task({
        "task": {"id": "123", "status": "queued", "model": "MiniMax-H3-Lite"}
    })
    assert result["provider_task_id"] == "123"
    assert result["status"] == "submitted"


def test_normalize_successful_task_requires_video_url():
    missing = normalize_h3_task({
        "task": {"id": "123", "status": "succeeded", "content": {}}
    })
    assert missing["status"] == "unknown"

    complete = normalize_h3_task({
        "task": {
            "id": "123",
            "status": "succeeded",
            "content": {"url": "https://cdn.example/video.mp4"},
            "duration": 5,
            "resolution": "480P",
        }
    })
    assert complete["status"] == "succeeded"
    assert complete["media_url"].endswith(".mp4")


def test_normalize_failure():
    result = normalize_h3_task({
        "task": {
            "id": "123",
            "status": "failed",
            "error_code": "quota",
            "error_message": "Insufficient balance",
        }
    })
    assert result["status"] == "failed"
    assert result["failure_code"] == "quota"


def test_h3_payload_accepts_first_and_last_frame_https_images():
    payload = build_h3_payload(
        "A cinematic scene", first_frame_image="https://cdn.example/first.jpg",
        last_frame_image="https://cdn.example/last.jpg",
    )
    assert payload["content"][1] == {
        "type": "image_url", "image_url": "https://cdn.example/first.jpg", "role": "first_frame"
    }
    assert payload["content"][2]["role"] == "last_frame"
    assert payload["ratio"] == "adaptive"


def test_h3_payload_accepts_last_frame_without_first_frame():
    payload = build_h3_payload("A scene", last_frame_image="https://cdn.example/end.webp")
    assert payload["content"][1]["role"] == "last_frame"


@pytest.mark.parametrize("url", [
    "http://cdn.example/frame.jpg", "file:///tmp/frame.jpg",
    "https://user:pass@cdn.example/frame.jpg",
])
def test_h3_payload_rejects_unsafe_frame_urls(url):
    with pytest.raises(ValueError, match="HTTPS"):
        build_h3_payload("A scene", first_frame_image=url)
