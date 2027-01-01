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
