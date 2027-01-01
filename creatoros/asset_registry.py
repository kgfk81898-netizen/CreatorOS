"""Project-scoped asset registration and integrity metadata."""
from __future__ import annotations

import hashlib
import os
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


def validate_provider_download_url(url: str, provider: str) -> None:
    """Allow only HTTPS URLs on provider-owned hostnames; never follow redirects."""
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise MediaIngestError("Provider output must be a credential-free HTTPS URL")
    if parsed.port not in (None, 443):
        raise MediaIngestError("Provider output must use standard HTTPS")
    if provider == "meshy":
        allowed = host == "meshy.ai" or host.endswith(".meshy.ai")
    else:
        raise MediaIngestError("No trusted download host policy exists for this provider")
    if not allowed:
        raise MediaIngestError("Provider output host is not allowlisted")


async def download_provider_asset(url: str, provider: str, destination: Path,
                                 max_bytes: int = 2_000_000_000) -> dict:
    """Download a trusted provider artifact without redirects and atomically store it."""
    import httpx
    validate_provider_download_url(url, provider)
    suffix = destination.suffix.lower()
    if suffix not in ALLOWED_ASSET_TYPES:
        raise MediaIngestError("Unsupported destination asset extension")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(destination.name + ".part")
    digest = hashlib.sha256()
    size = 0
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0),
                                     follow_redirects=False) as client:
            async with client.stream("GET", url, headers={"Accept": "*/*"}) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                expected = ALLOWED_ASSET_TYPES[suffix]
                compatible = content_type == expected or content_type == "application/octet-stream"
                if not compatible:
                    raise MediaIngestError(f"Unexpected provider content type: {content_type or 'missing'}")
                declared = response.headers.get("content-length")
                if declared:
                    try:
                        if int(declared) > max_bytes:
                            raise MediaIngestError("Provider asset exceeds configured maximum size")
                    except ValueError as exc:
                        raise MediaIngestError("Invalid provider content-length") from exc
                with temporary.open("wb") as stream:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        size += len(chunk)
                        if size > max_bytes:
                            raise MediaIngestError("Provider asset exceeds configured maximum size")
                        digest.update(chunk)
                        stream.write(chunk)
        if size < 16:
            raise MediaIngestError("Provider returned an unexpectedly small asset")
        os.replace(temporary, destination)
        return {"path": str(destination), "uri": destination.as_uri(),
                "size_bytes": size, "sha256": digest.hexdigest(),
                "content_type": ALLOWED_ASSET_TYPES[suffix]}
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
