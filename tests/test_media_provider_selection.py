import pytest

from creatoros.media_provider_selection import select_video_provider
from creatoros.minimax_provider import MiniMaxHailuoProvider


def test_prefers_fal_when_server_credentials_are_configured():
    selected = select_video_provider(
        fal_key="server-secret", fal_video_endpoint="vendor/model",
        minimax_api_key="minimax-secret", luma_api_key="luma-secret", duration_seconds=6,
    )
    assert selected is not None
    assert selected.name == "fal"


@pytest.mark.parametrize("duration", [6, 10])
def test_selects_minimax_before_luma_when_fal_is_not_configured(duration):
    selected = select_video_provider(
        minimax_api_key="minimax-secret", luma_api_key="luma-secret",
        duration_seconds=duration,
    )
    assert selected is not None
    assert selected.name == "minimax_hailuo_2_3"


@pytest.mark.parametrize("duration", [5, 10])
def test_uses_luma_when_minimax_is_not_eligible(duration):
    selected = select_video_provider(
        minimax_api_key="", luma_api_key="luma-secret", duration_seconds=duration,
    )
    assert selected is not None
    assert selected.name == "luma_ray_3_2"


def test_returns_no_provider_without_credentials():
    assert select_video_provider(duration_seconds=6) is None


def test_fal_requires_both_key_and_endpoint():
    assert select_video_provider(fal_key="secret", duration_seconds=6) is None


def test_minimax_payload_validates_duration_and_resolution():
    payload = MiniMaxHailuoProvider.build_payload("A cinematic street scene", 6, "1080P")
    assert payload["model"] == "MiniMax-Hailuo-2.3"
    assert payload["resolution"] == "1080P"
    with pytest.raises(ValueError):
        MiniMaxHailuoProvider.build_payload("scene", 10, "1080P")
    with pytest.raises(ValueError):
        MiniMaxHailuoProvider.build_payload("scene", 5)


def test_minimax_payload_rejects_overlong_prompt():
    with pytest.raises(ValueError):
        MiniMaxHailuoProvider.build_payload("x" * 2001, 6)



def test_minimax_payload_uses_https_first_frame_as_image_to_video_input():
    payload = MiniMaxHailuoProvider.build_payload(
        "A cinematic scene", 6, first_frame_image="https://cdn.example.com/frame.jpg"
    )
    assert payload["first_frame_image"] == "https://cdn.example.com/frame.jpg"


@pytest.mark.parametrize("url", [
    "http://cdn.example.com/frame.jpg",
    "file:///tmp/frame.jpg",
    "https://user:pass@cdn.example.com/frame.jpg",
])
def test_minimax_payload_rejects_unsafe_first_frame_urls(url):
    with pytest.raises(ValueError):
        MiniMaxHailuoProvider.build_payload("A cinematic scene", 6, first_frame_image=url)


@pytest.mark.parametrize("duration", [4, 5, 6, 10, 15])
def test_selects_h3_for_supported_durations_before_legacy_hailuo(duration):
    selected = select_video_provider(minimax_api_key="minimax-secret", duration_seconds=duration)
    assert selected is not None
    assert selected.name == "minimax_h3"
