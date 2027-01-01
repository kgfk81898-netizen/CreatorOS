"""Project-scoped asset registration and integrity metadata."""
from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path

from creatoros.media_pipeline import MediaIngestError

# Deliberately narrow. Unknown formats are rejected rather than trusted by extension.
ALLOWED_ASSET_TYPES = {
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".obj": "model/obj",
    ".fbx": "application/octet-stream",
    ".usd": "model/vnd.usd",
    ".usdz": "model/vnd.usdz+zip",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".flac": "audio/flac",
}

def inspect_project_asset(relative_path: str, storage_root: Path, project_id: str,
                          max_bytes: int = 2_000_000_000) -> dict:
    """Validate an already-downloaded file inside one project's media directory."""
    if not relative_path or Path(relative_path).is_absolute():
        raise MediaIngestError("Asset path must be relative to project media storage")
    if "\\" in relative_path or "\x00" in relative_path:
        raise MediaIngestError("Asset path contains invalid characters")
    root = storage_root.resolve()
    project_root = (root / project_id).resolve()
    if not project_root.is_relative_to(root):
        raise MediaIngestError("Invalid project media directory")
    candidate = (project_root / relative_path).resolve()
    if not candidate.is_relative_to(project_root) or not candidate.is_file():
        raise MediaIngestError("Asset file is missing or outside this project's media directory")
    suffix = candidate.suffix.lower()
    if suffix not in ALLOWED_ASSET_TYPES:
        raise MediaIngestError("Unsupported asset file extension")
    size = candidate.stat().st_size
    if size <= 0 or size > max_bytes:
        raise MediaIngestError("Asset size is empty or exceeds the configured maximum")
    digest = hashlib.sha256()
    with candidate.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {
        "path": str(candidate),
        "uri": candidate.as_uri(),
        "filename": candidate.name,
        "extension": suffix,
        "content_type": ALLOWED_ASSET_TYPES[suffix],
        "size_bytes": size,
        "sha256": digest.hexdigest(),
    }
