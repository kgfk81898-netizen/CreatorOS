"""Safe durable media ingestion for completed Luma video generations."""
from __future__ import annotations
import asyncio
import hashlib
import json
import os
from pathlib import Path
from urllib.parse import urlparse
import httpx

class MediaIngestError(RuntimeError):
    pass

def validate_luma_output_url(url: str) -> None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    allowed = host.endswith(".s3.amazonaws.com") or (
        ".s3." in host and host.endswith(".amazonaws.com")
    )
    if parsed.scheme != "https" or not allowed or parsed.username or parsed.password:
        raise MediaIngestError("Output URL is not an approved HTTPS S3 host")

async def download_luma_video(url: str, destination: Path, max_bytes: int = 2_000_000_000) -> dict:
    validate_luma_output_url(url)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.sha256()
    size = 0
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15), follow_redirects=False) as client:
            async with client.stream("GET", url, headers={"Accept": "video/mp4"}) as response:
                response.raise_for_status()
                content_type = response.headers.get("content-type", "").lower()
                if not (content_type.startswith("video/") or "octet-stream" in content_type):
                    raise MediaIngestError(f"Unexpected media content type: {content_type or 'missing'}")
                declared = response.headers.get("content-length")
                if declared and int(declared) > max_bytes:
                    raise MediaIngestError("Video exceeds configured maximum size")
                with temporary.open("wb") as output:
                    async for chunk in response.aiter_bytes(1024 * 1024):
                        size += len(chunk)
                        if size > max_bytes:
                            raise MediaIngestError("Video exceeds configured maximum size")
                        digest.update(chunk)
                        output.write(chunk)
        if size < 1024:
            raise MediaIngestError("Downloaded video is unexpectedly small")
        os.replace(temporary, destination)
        return {"path": str(destination), "size_bytes": size, "sha256": digest.hexdigest()}
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

async def probe_video(path: Path) -> dict:
    process = await asyncio.create_subprocess_exec(
        "ffprobe", "-v", "error", "-show_entries",
        "format=duration,size,format_name:stream=codec_type,codec_name,width,height,r_frame_rate",
        "-of", "json", str(path),
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await process.communicate()
    if process.returncode != 0:
        raise MediaIngestError("ffprobe rejected the media: " + stderr.decode("utf-8", "replace")[:500])
    try:
        data = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise MediaIngestError("ffprobe returned invalid JSON") from exc
    streams = data.get("streams", [])
    if not any(s.get("codec_type") == "video" for s in streams):
        raise MediaIngestError("Downloaded file contains no video stream")
    return {"format": data.get("format", {}), "streams": streams}
