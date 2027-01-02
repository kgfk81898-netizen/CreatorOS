"""Safe durable media ingestion for completed Luma video generations."""
from __future__ import annotations
import asyncio
import hashlib
import ipaddress
import json
import os
import socket
from pathlib import Path
from urllib.parse import urlparse
import httpx

class MediaIngestError(RuntimeError):
    pass

def validate_luma_output_url(url: str) -> None:
    """Validate a provider-issued presigned URL without assuming its storage vendor.

    Luma documents presigned output URLs but does not guarantee an AWS S3 hostname.
    The URL is obtained by polling Luma over authenticated HTTPS, not from user input.
    Require HTTPS/443, reject userinfo, and reject DNS answers that are not globally
    routable. The download client separately disables redirects.
    """
    parsed = urlparse(url)
    host = (parsed.hostname or "").rstrip(".").lower()
    try:
        port = parsed.port
    except ValueError as exc:
        raise MediaIngestError("Output URL has an invalid port") from exc
    if (
        parsed.scheme != "https"
        or not host
        or port not in (None, 443)
        or parsed.username
        or parsed.password
    ):
        raise MediaIngestError("Output URL must be HTTPS on port 443 without userinfo")

    try:
        records = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise MediaIngestError("Output URL hostname could not be resolved") from exc
    addresses = {record[4][0].split("%", 1)[0] for record in records}
    if not addresses:
        raise MediaIngestError("Output URL hostname has no address records")
    try:
        if any(not ipaddress.ip_address(address).is_global for address in addresses):
            raise MediaIngestError("Output URL resolves to a non-public network address")
    except ValueError as exc:
        raise MediaIngestError("Output URL hostname returned an invalid IP address") from exc

async def download_luma_video(url: str, destination: Path, max_bytes: int = 2_000_000_000) -> dict:
    await asyncio.to_thread(validate_luma_output_url, url)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".part")
    digest = hashlib.sha256()
    size = 0
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=15), follow_redirects=False, trust_env=False) as client:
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

async def probe_video(path: Path, ffprobe_binary: str = "ffprobe") -> dict:
    process = await asyncio.create_subprocess_exec(
        ffprobe_binary, "-v", "error", "-show_entries",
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


def _srt_timestamp(milliseconds: int) -> str:
    hours, remainder = divmod(milliseconds, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    seconds, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"

def write_srt(cues: list[dict], destination: Path) -> Path:
    if len(cues) > 5000:
        raise MediaIngestError("Subtitle track exceeds 5000 cues")
    lines, previous_start = [], -1
    for index, cue in enumerate(cues, 1):
        start, end = int(cue["start_ms"]), int(cue["end_ms"])
        caption = str(cue["text"]).replace("\r", " ").replace("\n", " ").strip()
        if start < 0 or end <= start or start < previous_start or not caption or len(caption) > 1000:
            raise MediaIngestError("Invalid subtitle cue timing or text")
        previous_start = start
        lines.extend([str(index), f"{_srt_timestamp(start)} --> {_srt_timestamp(end)}", caption, ""])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("\n".join(lines), encoding="utf-8")
    return destination

def build_audio_finish_command(video_path: Path, audio_paths: list[Path],
    offsets_ms: list[int], gains: list[float], output_path: Path,
    subtitles_path: Path | None = None, ffmpeg_binary: str = "ffmpeg") -> list[str]:
    if not audio_paths or len(audio_paths) > 32:
        raise MediaIngestError("Final audio mix requires between 1 and 32 audio tracks")
    if len(audio_paths) != len(offsets_ms) or len(audio_paths) != len(gains):
        raise MediaIngestError("Audio paths, offsets and gains must have matching lengths")
    if any(x < 0 or x > 86400000 for x in offsets_ms) or any(x < 0 or x > 4 for x in gains):
        raise MediaIngestError("Audio offsets or gains are outside supported bounds")
    command = [ffmpeg_binary, "-hide_banner", "-y", "-i", str(video_path)]
    for path in audio_paths:
        command.extend(["-i", str(path)])
    subtitle_index = 1 + len(audio_paths)
    if subtitles_path:
        command.extend(["-i", str(subtitles_path)])
    filters, labels = [], []
    for i, (offset, gain) in enumerate(zip(offsets_ms, gains), 1):
        label = f"a{i}"
        filters.append(f"[{i}:a:0]aresample=48000,asetpts=PTS-STARTPTS,volume={gain},adelay={offset}|{offset}[{label}]")
        labels.append(f"[{label}]")
    filters.append("".join(labels) + f"amix=inputs={len(audio_paths)}:duration=longest:normalize=0,"
                   "loudnorm=I=-16:LRA=11:TP=-1.5[aout]")
    command.extend(["-filter_complex", ";".join(filters), "-map", "0:v:0", "-map", "[aout]",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
                    "-movflags", "+faststart"])
    if subtitles_path:
        command.extend(["-map", f"{subtitle_index}:s:0", "-c:s", "mov_text"])
    command.append(str(output_path))
    return command

async def finish_video_with_audio(video_path: Path, audio_paths: list[Path],
    offsets_ms: list[int], gains: list[float], output_path: Path,
    subtitles_path: Path | None = None, ffmpeg_binary: str = "ffmpeg",
    timeout_seconds: int = 7200) -> dict:
    if not video_path.is_file() or any(not p.is_file() for p in audio_paths):
        raise MediaIngestError("Video or audio input file is missing")
    if subtitles_path and not subtitles_path.is_file():
        raise MediaIngestError("Subtitle file is missing")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_name(output_path.stem + ".rendering.mp4")
    temporary.unlink(missing_ok=True)
    command = build_audio_finish_command(video_path, audio_paths, offsets_ms, gains,
                                         temporary, subtitles_path, ffmpeg_binary)
    try:
        process = await asyncio.create_subprocess_exec(*command, stdout=asyncio.subprocess.PIPE,
                                                       stderr=asyncio.subprocess.PIPE)
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=timeout_seconds)
        except asyncio.TimeoutError:
            process.kill()
            await process.communicate()
            raise
        if process.returncode != 0:
            raise MediaIngestError("FFmpeg audio finish failed: " + stderr.decode("utf-8", "replace")[-1500:])
        if not temporary.is_file() or temporary.stat().st_size < 1024:
            raise MediaIngestError("FFmpeg did not produce a valid final file")
        os.replace(temporary, output_path)
        digest = hashlib.sha256()
        with output_path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(chunk)
        return {"path": str(output_path), "size_bytes": output_path.stat().st_size,
                "sha256": digest.hexdigest(), "audio_track_count": len(audio_paths),
                "subtitles_embedded": bool(subtitles_path)}
    except asyncio.TimeoutError as exc:
        raise MediaIngestError("Audio finishing exceeded its time limit") from exc
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
