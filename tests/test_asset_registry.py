from pathlib import Path
import pytest

from creatoros.asset_registry import inspect_project_asset
from creatoros.media_pipeline import MediaIngestError


def test_inspect_project_asset_records_integrity_metadata(tmp_path):
    root = tmp_path / "media"
    asset = root / "project-1" / "models" / "hero.glb"
    asset.parent.mkdir(parents=True)
    asset.write_bytes(b"glTF-binary-test")
    result = inspect_project_asset("models/hero.glb", root, "project-1")
    assert result["filename"] == "hero.glb"
    assert result["content_type"] == "model/gltf-binary"
    assert result["size_bytes"] == len(b"glTF-binary-test")
    assert len(result["sha256"]) == 64
    assert result["uri"].startswith("file://")


@pytest.mark.parametrize("relative_path", [
    "../other/secret.glb", "/etc/passwd", "../../project-2/asset.glb",
    "missing.glb", "notes.txt", "folder\\asset.glb",
])
def test_inspect_project_asset_rejects_escape_missing_or_unknown_files(tmp_path, relative_path):
    root = tmp_path / "media"
    (root / "project-1").mkdir(parents=True)
    with pytest.raises(MediaIngestError):
        inspect_project_asset(relative_path, root, "project-1")


def test_inspect_project_asset_enforces_size_limit(tmp_path):
    root = tmp_path / "media"
    folder = root / "project-1"
    folder.mkdir(parents=True)
    (folder / "large.png").write_bytes(b"12345")
    with pytest.raises(MediaIngestError):
        inspect_project_asset("large.png", root, "project-1", max_bytes=4)


from creatoros.asset_registry import validate_provider_download_url


@pytest.mark.parametrize("url", [
    "https://assets.meshy.ai/models/result.glb?signature=temporary",
    "https://cdn.meshy.ai/result.glb",
])
def test_provider_download_accepts_meshy_https_hosts(url):
    validate_provider_download_url(url, "meshy")


@pytest.mark.parametrize("url", [
    "http://assets.meshy.ai/result.glb",
    "https://assets.meshy.ai.evil.example/result.glb",
    "https://127.0.0.1/private.glb",
    "https://user:pass@assets.meshy.ai/result.glb",
    "https://assets.meshy.ai:8443/result.glb",
])
def test_provider_download_rejects_unsafe_urls(url):
    with pytest.raises(MediaIngestError):
        validate_provider_download_url(url, "meshy")


def test_provider_download_rejects_unknown_provider():
    with pytest.raises(MediaIngestError):
        validate_provider_download_url("https://example.com/file.glb", "unknown")
