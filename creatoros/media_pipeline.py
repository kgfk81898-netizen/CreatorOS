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


def local_media_path(asset_url: str, storage_root: Path) -> Path:
    """Resolve only file:// assets contained inside the configured media root."""
    from urllib.parse import unquote
    parsed = urlparse(asset_url)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        raise MediaIngestError("Assembly accepts archived local file:// assets only")
    candidate = Path(unquote(parsed.path)).resolve()
    root = storage_root.resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        raise MediaIngestError("Archived media path is missing or outside media storage")
    return candidate

def build_assembly_command(
    input_paths: list[Path],
    output_path: Path,
    ffmpeg_binary: str = "ffmpeg",
    width: int = 1920,
    height: int = 1080,
    frame_rate: int = 24,
) -> list[str]:
    if not input_paths or len(input_paths) > 200:
        raise MediaIngestError("Assembly requires between 1 and 200 video clips")
    if width < 320 or height < 240 or frame_rate not in (24, 25, 30, 48, 50, 60):
        raise MediaIngestError("Unsupported assembly output profile")
    command = [ffmpeg_binary, "-hide_banner", "-y"]
    for path in input_paths:
        command.extend(["-i", str(path)])
    filters = []
    labels = []
    for index in range(len(input_paths)):
        label = f"v{index}"
        filters.append(
            f"[{index}:v:0]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,"
            f"fps={frame_rate},setsar=1,format=yuv420p[{label}]"
        )
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"concat=n={len(input_paths)}:v=1:a=0[outv]")
    command.extend([
        "-filter_complex", ";".join(filters), "-map", "[outv]", "-an",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(output_path)
    ])
    return command

async def assemble_picture_cut(
    input_paths: list[Path],
    output_path: Path,
    ffmpeg_binary: str = "ffmpeg",
    timeout_seconds: int = 7200,
) -> dict:
    """Normalize and concatenate picture clips into one H.264 MP4; audio is intentionally omitted."""
    if not input_paths or len(input_paths) > 200:
        raise MediaIngestError("Assembly requires between 1 and 200 video clips")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.stem + ".rendering.mp4")
    temporary.unlink(missing_ok=True)
    command = build_assembly_command(input_paths, temporary, ffmpeg_binary)
    try:
        process = await asyncio.create_subprocess_exec(
            *command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            process.kill()
            await process.communicate()
            raise
        if process.returncode != 0:
            raise MediaIngestError("FFmpeg assembly failed: " + stderr.decode("utf-8", "replace")[-1500:])
        if not temporary.is_file() or temporary.stat().st_size < 1024:
            raise MediaIngestError("FFmpeg did not produce a valid output file")
        os.replace(temporary, output_path)
        digest = hashlib.sha256()
        with output_path.open("rb") as rendered:
            for chunk in iter(lambda: rendered.read(1024 * 1024), b""):
                digest.update(chunk)
        return {"path": str(output_path), "size_bytes": output_path.stat().st_size,
                "clip_count": len(input_paths), "sha256": digest.hexdigest()}
    except asyncio.TimeoutError as exc:
        raise MediaIngestError("FFmpeg assembly exceeded its time limit") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
