import pytest

from creatoros.media_provider_selection import select_video_provider


def test_prefers_fal_when_server_credentials_are_configured():
    selected = select_video_provider(
        fal_key="server-secret", fal_video_endpoint="vendor/model",
        luma_api_key="luma-secret", duration_seconds=5,
    )
    assert selected is not None
    assert selected.name == "fal"
    assert selected.reason == "configured_server_credentials"


@pytest.mark.parametrize("duration", [5, 10])
def test_uses_luma_as_automatic_fallback_when_fal_is_not_configured(duration):
    selected = select_video_provider(
        fal_key="", fal_video_endpoint="", luma_api_key="luma-secret",
        duration_seconds=duration,
    )
    assert selected is not None
    assert selected.name == "luma_ray_3_2"


def test_does_not_select_luma_for_unsupported_duration():
    assert select_video_provider(
        fal_key="", fal_video_endpoint="", luma_api_key="luma-secret",
        duration_seconds=8,
    ) is None


def test_returns_no_provider_when_platform_has_no_server_credentials():
    assert select_video_provider(
        fal_key="", fal_video_endpoint="", luma_api_key="",
        duration_seconds=5,
    ) is None


def test_fal_requires_both_server_key_and_model_endpoint():
    assert select_video_provider(
        fal_key="server-secret", fal_video_endpoint="",
        luma_api_key="", duration_seconds=5,
    ) is None
