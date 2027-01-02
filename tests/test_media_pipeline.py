import pytest
from creatoros.media_pipeline import validate_luma_output_url, MediaIngestError

@pytest.mark.parametrize("url", [
    "https://bucket.s3.amazonaws.com/generation.mp4?signature=secret",
    "https://storage.lumalabs.ai/generations/output.mp4?signature=secret",
    "https://storage.example.net/generation.mp4?signature=secret",
])
def test_accepts_https_public_presigned_output_urls(url, monkeypatch):
    monkeypatch.setattr(
        "creatoros.media_pipeline.socket.getaddrinfo",
        lambda *args, **kwargs: [(None, None, None, None, ("93.184.216.34", 443))],
    )
    validate_luma_output_url(url)


@pytest.mark.parametrize("url", [
    "http://bucket.s3.amazonaws.com/video.mp4",
    "https://user:pass@bucket.s3.amazonaws.com/video.mp4",
    "https://bucket.s3.amazonaws.com:8443/video.mp4",
    "file:///etc/passwd",
])
def test_rejects_unsafe_output_url_shapes(url):
    with pytest.raises(MediaIngestError):
        validate_luma_output_url(url)


@pytest.mark.parametrize("address", [
    "127.0.0.1",
    "10.0.0.8",
    "169.254.169.254",
    "::1",
    "fc00::1",
])
def test_rejects_output_hosts_resolving_to_private_or_link_local_ips(address, monkeypatch):
    monkeypatch.setattr(
        "creatoros.media_pipeline.socket.getaddrinfo",
        lambda *args, **kwargs: [(None, None, None, None, (address, 443))],
    )
    with pytest.raises(MediaIngestError, match="non-public"):
        validate_luma_output_url("https://storage.example.net/video.mp4")


def test_rejects_output_host_when_dns_resolution_fails(monkeypatch):
    def fail_dns(*args, **kwargs):
        raise OSError("DNS unavailable")
    monkeypatch.setattr("creatoros.media_pipeline.socket.getaddrinfo", fail_dns)
    with pytest.raises(MediaIngestError, match="could not be resolved"):
        validate_luma_output_url("https://storage.example.net/video.mp4")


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


from pathlib import Path
from creatoros.media_pipeline import build_audio_finish_command, write_srt, MediaIngestError

def test_audio_finish_command_mixes_and_embeds_subtitles():
    cmd = build_audio_finish_command(Path("/p/picture.mp4"),
        [Path("/p/dialogue.wav"), Path("/p/music.wav")], [0, 1200], [1.0, 0.25],
        Path("/p/final.mp4"), Path("/p/subtitles.srt"))
    joined = " ".join(cmd)
    assert "amix=inputs=2" in joined
    assert "loudnorm=I=-16:LRA=11:TP=-1.5" in joined
    assert "adelay=1200|1200" in joined
    assert "-map 3:s:0" in joined
    assert joined.count("-map 0:v:0") == 1
    assert "mov_text" in joined
    assert "-shortest" not in joined

def test_audio_finish_rejects_invalid_parameters():
    with pytest.raises(MediaIngestError):
        build_audio_finish_command(Path("v"), [], [], [], Path("o"))
    with pytest.raises(MediaIngestError):
        build_audio_finish_command(Path("v"), [Path("a")], [0, 1], [1.0], Path("o"))
    with pytest.raises(MediaIngestError):
        build_audio_finish_command(Path("v"), [Path("a")], [0], [5.0], Path("o"))

def test_write_srt_formats_and_sanitizes_caption_text(tmp_path):
    result = write_srt([{"start_ms": 1500, "end_ms": 3200, "text": "Hello\nthere"}],
                       tmp_path / "subtitles.srt")
    assert result.read_text(encoding="utf-8") == "1\n00:00:01,500 --> 00:00:03,200\nHello there\n"
    with pytest.raises(MediaIngestError):
        write_srt([{"start_ms": 2000, "end_ms": 1000, "text": "bad"}], tmp_path / "bad.srt")


def test_write_srt_preserves_arabic_and_uses_real_srt_line_breaks(tmp_path):
    result = write_srt([{"start_ms": 0, "end_ms": 2500, "text": "مرحبا\nبالعالم"}],
                       tmp_path / "arabic.srt")
    content = result.read_text(encoding="utf-8")
    assert content == "1\n00:00:00,000 --> 00:00:02,500\nمرحبا بالعالم\n"
    assert "\\n" not in content
