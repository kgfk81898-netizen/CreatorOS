import pytest
from creatoros.media_pipeline import validate_luma_output_url, MediaIngestError

@pytest.mark.parametrize("url", [
    "https://bucket.s3.amazonaws.com/generation.mp4?signature=secret",
    "https://bucket.s3.us-east-1.amazonaws.com/generation.mp4?signature=secret",
])
def test_accepts_https_s3_output_urls(url):
    validate_luma_output_url(url)

@pytest.mark.parametrize("url", [
    "http://bucket.s3.amazonaws.com/video.mp4",
    "https://evil.example/video.mp4",
    "https://bucket.s3.amazonaws.com.evil.example/video.mp4",
    "https://user:pass@bucket.s3.amazonaws.com/video.mp4",
    "file:///etc/passwd",
])
def test_rejects_untrusted_output_urls(url):
    with pytest.raises(MediaIngestError):
        validate_luma_output_url(url)


from pathlib import Path
from creatoros.media_pipeline import build_assembly_command, local_media_path, MediaIngestError

def test_build_assembly_command_normalizes_and_concatenates_video_only():
    command = build_assembly_command([Path("/media/a.mp4"), Path("/media/b.mp4")], Path("/media/out.mp4"))
    assert command[0] == "ffmpeg"
    joined = " ".join(command)
    assert "scale=1920:1080" in joined
    assert "fps=24" in joined
    assert "concat=n=2:v=1:a=0" in joined
    assert "-an" in command
    assert "libx264" in command
    assert command[-1] == "/media/out.mp4"

def test_build_assembly_command_rejects_empty_and_excessive_lists():
    with pytest.raises(MediaIngestError):
        build_assembly_command([], Path("/tmp/out.mp4"))
    with pytest.raises(MediaIngestError):
        build_assembly_command([Path(f"/m/{i}.mp4") for i in range(201)], Path("/tmp/out.mp4"))

def test_local_media_path_blocks_path_escape(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    outside = tmp_path / "outside.mp4"
    outside.write_bytes(b"video")
    with pytest.raises(MediaIngestError):
        local_media_path(outside.as_uri(), root)

def test_local_media_path_accepts_existing_file_under_storage_root(tmp_path):
    root = tmp_path / "media"
    root.mkdir()
    video = root / "shot.mp4"
    video.write_bytes(b"video")
    assert local_media_path(video.as_uri(), root) == video.resolve()
