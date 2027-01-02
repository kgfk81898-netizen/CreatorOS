import pytest
from creatoros.luma_provider import build_ray32_payload, _validated_generation_id

def test_ray32_multikeyframe_payload_uses_documented_parallel_arrays():
    payload = build_ray32_payload("A slow dolly toward the character", 5,
        keyframe_uris=["https://assets.example/start.png","https://assets.example/mid.png","https://assets.example/end.png"],
        keyframe_indexes=[0, 60, 120])
    assert payload["model"] == "ray-3.2"
    assert payload["type"] == "video"
    assert payload["video"]["duration"] == "5s"
    assert payload["video"]["resolution"] == "1080p"
    assert payload["video"]["keyframe_indexes"] == [0, 60, 120]
    assert len(payload["video"]["keyframes"]) == 3

def test_ray32_allows_explicit_720p_preview_profile():
    payload = build_ray32_payload("A camera test", 5, resolution="720p")
    assert payload["video"]["resolution"] == "720p"


def test_ray32_rejects_mismatched_keyframe_arrays():
    with pytest.raises(ValueError, match="equal lengths"):
        build_ray32_payload("test", 5, keyframe_uris=["https://a.example/1.png"], keyframe_indexes=[])

def test_ray32_rejects_duplicate_or_out_of_range_frame_indexes():
    with pytest.raises(ValueError, match="unique"):
        build_ray32_payload("test", 5, keyframe_uris=["https://a.example/1.png","https://a.example/2.png"], keyframe_indexes=[0,0])
    with pytest.raises(ValueError, match="between 0 and 120"):
        build_ray32_payload("test", 5, keyframe_uris=["https://a.example/1.png"], keyframe_indexes=[121])

def test_ray32_rejects_ten_second_start_end_frames():
    with pytest.raises(ValueError, match="10s requests"):
        build_ray32_payload("test", 10, start_frame_uri="https://a.example/start.png")

def test_ray32_rejects_unsupported_duration_and_non_https_reference():
    with pytest.raises(ValueError, match="5s or 10s"):
        build_ray32_payload("test", 6)
    with pytest.raises(ValueError, match="HTTPS"):
        build_ray32_payload("test", 5, keyframe_uris=["http://example.com/a.png"], keyframe_indexes=[0])


def test_luma_generation_id_must_be_a_uuid():
    assert _validated_generation_id("D290F1EE-6C54-4B01-90E6-D701748F0851") == "d290f1ee-6c54-4b01-90e6-d701748f0851"
    with pytest.raises(ValueError, match="valid UUID"):
        _validated_generation_id("https://attacker.example/path")


def test_ray32_accepts_supported_five_and_ten_second_durations():
    assert build_ray32_payload("A cinematic scene", 5)["video"]["duration"] == "5s"
    assert build_ray32_payload("A cinematic scene", 10)["video"]["duration"] == "10s"
