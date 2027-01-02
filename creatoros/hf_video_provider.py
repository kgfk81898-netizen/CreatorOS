"""Free Hugging Face ZeroGPU video provider for CreatorOS.

Uses a public Gradio Space as an API; no GPU is allocated on the CreatorOS host.
The Space is configurable so it can be replaced without changing application code.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import httpx


DEFAULT_SPACE = "OpenKing/wan2-video-generation"
SPACE_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MAX_VIDEO_BYTES = 35 * 1024 * 1024


class HuggingFaceVideoError(RuntimeError):
    """A safe, user-displayable video provider error."""


def configured_space() -> str:
    space = os.getenv("CREATOROS_HF_VIDEO_SPACE", DEFAULT_SPACE).strip()
    if not SPACE_RE.fullmatch(space):
        raise HuggingFaceVideoError("Invalid Hugging Face Space identifier.")
    return space


def provider_status() -> dict[str, Any]:
    return {
        "id": "huggingface-zerogpu-wan22",
        "name": "Hugging Face ZeroGPU · Wan 2.2",
        "configured": True,
        "space": configured_space(),
        "token_configured": bool(os.getenv("CREATOROS_HF_TOKEN") or os.getenv("HF_TOKEN")),
        "cost": 0,
        "limits": "Public Space and ZeroGPU daily quota/queue apply; availability is not guaranteed.",
        "mode": "text-to-video",
        "status": "public-space-unverified-until-first-generation",
    }


def _extract_video_path(result: Any) -> Path:
    # The Space returns (gr.Video, status_text); Gradio client versions may
    # represent the video as a local path or a FileData-like dictionary.
    video = result[0] if isinstance(result, (tuple, list)) and result else result
    if isinstance(video, dict):
        candidate = video.get("path") or video.get("url")
    else:
        candidate = video
    if not isinstance(candidate, str) or not candidate:
        raise HuggingFaceVideoError("The video Space returned no video file.")
    path = Path(candidate)
    if path.is_file():
        return path
    if candidate.startswith(("https://", "http://")):
        try:
            response = httpx.get(candidate, timeout=httpx.Timeout(60.0, connect=10.0), follow_redirects=False)
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise HuggingFaceVideoError("Could not download the generated video from the Space.") from exc
        if len(response.content) > MAX_VIDEO_BYTES:
            raise HuggingFaceVideoError("Generated video exceeds CreatorOS's 35 MiB free-storage limit.")
        import tempfile
        handle, name = tempfile.mkstemp(prefix="creatoros-hf-", suffix=".mp4")
        with os.fdopen(handle, "wb") as stream:
            stream.write(response.content)
        return Path(name)
    raise HuggingFaceVideoError("The video Space returned an inaccessible file reference.")


def generate_video(prompt: str, *, width: int = 832, height: int = 512,
                   frames: int = 49, steps: int = 20, guidance: float = 5.0,
                   seed: int = -1) -> bytes:
    """Generate a short MP4 using the public Space's documented Gradio function."""
    prompt = prompt.strip()
    if not 12 <= len(prompt) <= 1200:
        raise HuggingFaceVideoError("Prompt must contain between 12 and 1,200 characters.")
    if width != 832 or height != 512 or frames != 49 or steps != 20:
        # Keep the first proof-of-concept bounded and predictable.
        raise HuggingFaceVideoError("The first-video preset is fixed at 832×512, 49 frames and 20 steps.")
    token = (os.getenv("CREATOROS_HF_TOKEN") or os.getenv("HF_TOKEN") or "").strip()
    if not token:
        raise HuggingFaceVideoError("A free Hugging Face access token is required for ZeroGPU. Configure CREATOROS_HF_TOKEN on the CreatorOS service.")
    try:
        from gradio_client import Client
        client = Client(configured_space(), token=token, verbose=False)
        result = client.predict(
            prompt,
            None,       # no input image: text-to-video
            width,
            height,
            frames,
            steps,
            guidance,
            seed,
            api_name="/generate_video",
        )
        path = _extract_video_path(result)
        try:
            data = path.read_bytes()
        finally:
            # The Gradio client may cache files in its own managed directory;
            # only remove files created by our own HTTP download path.
            if path.name.startswith("creatoros-hf-"):
                path.unlink(missing_ok=True)
    except HuggingFaceVideoError:
        raise
    except Exception as exc:
        message = str(exc).lower()
        if any(token in message for token in ("quota", "rate limit", "too many", "zerogpu")):
            raise HuggingFaceVideoError("Hugging Face ZeroGPU is busy or its free quota is exhausted. Try again later.") from exc
        raise HuggingFaceVideoError("Hugging Face video generation failed. Check Space availability and try again.") from exc

    if not data or len(data) > MAX_VIDEO_BYTES:
        raise HuggingFaceVideoError("Generated video is empty or exceeds the 35 MiB free-storage limit.")
    if len(data) < 12 or data[4:8] != b"ftyp":
        raise HuggingFaceVideoError("The provider result is not a valid MP4 video.")
    return data
