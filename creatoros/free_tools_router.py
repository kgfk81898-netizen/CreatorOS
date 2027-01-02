"""HTTP routes for zero-cost tools; mounted by free_app.py."""
import os
import hashlib
import secrets
from datetime import timedelta
from io import BytesIO
from uuid import uuid4
from urllib.parse import urlparse

import httpx
from datetime import datetime, timezone
from sqlalchemy import DateTime, Integer, LargeBinary, String, Text, select, update
from sqlalchemy.orm import Mapped, mapped_column
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from creatoros.config import settings
from creatoros.db import SessionLocal
from creatoros.models import Base

from creatoros.free_tools import (
    FreeToolError, submit_free_tts, get_free_tts_result, search_polyhaven_assets,
)

router = APIRouter(prefix="/free-tools", tags=["Free tools"])


class FreeTTSRequest(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    language: str = Field(default="ar", min_length=2, max_length=8)
    voice: str | None = Field(default=None, max_length=100)


@router.get("")
async def free_tools_status():
    return {
        "policy": "free-only",
        "tools": [
            {"id": "tts-ai-piper", "name": "Piper Text-to-Speech", "cost": 0,
             "limits": "500 characters/request; 5,000 characters/day/IP; provider limits apply",
             "commercial_use": False, "status": "public-free-tier"},
            {"id": "polyhaven", "name": "Poly Haven Assets", "cost": 0,
             "license": "CC0", "status": "public-api"},
            {"id": "comfyui-local", "name": "ComfyUI local", "cost": 0,
             "limits": "Uses your own connected hardware; no hosted GPU included",
             "status": "requires-local-server"},
            {"id": "ollama-local", "name": "Ollama local models", "cost": 0,
             "limits": "Uses your own connected hardware; no hosted inference included",
             "status": "requires-local-server"},
            {"id": "ffmpeg", "name": "FFmpeg", "cost": 0,
             "status": "requires-worker-installation"},
            {"id": "kaggle-wan22", "name": "Kaggle + Wan 2.2 TI2V-5B", "cost": 0,
             "limits": "GPU quota and availability are controlled by Kaggle; notebook worker runs one queued job per session",
             "status": "manual-notebook-worker"},
            {"id": "colab-wan22", "name": "Google Colab + Wan 2.2 TI2V-5B", "cost": 0,
             "limits": "Free GPU availability and runtime limits are dynamic; notebook worker runs one queued job per session",
             "status": "manual-notebook-worker"},
            {"id": "lightning-ai-trial", "name": "Lightning AI GPU promotional credits", "cost": "promotional-credits-only",
             "limits": "Promotional credits are eligibility-dependent and finite; GPU compute is metered and may become billable",
             "status": "optional-trial-not-auto-enabled"},
        ],
        "paid_providers": "Blocked by the free_app deployment middleware.",
    }


@router.get("/local-status")
async def local_services_status():
    """Probe only explicitly configured local service endpoints; never scans a network."""
    results = {}
    endpoints = {
        "comfyui": (settings.comfyui_base_url or os.getenv("CREATOROS_COMFYUI_BASE_URL", "")).strip().rstrip("/"),
        "ollama": (settings.ollama_base_url or os.getenv("CREATOROS_OLLAMA_BASE_URL", "")).strip().rstrip("/"),
    }
    async with httpx.AsyncClient(timeout=httpx.Timeout(3.0, connect=2.0), follow_redirects=False) as client:
        for name, base in endpoints.items():
            if not base:
                results[name] = {"configured": False, "connected": False, "message": "Endpoint not configured"}
                continue
            parsed = urlparse(base)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
                results[name] = {"configured": True, "connected": False, "message": "Invalid endpoint URL"}
                continue
            if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
                results[name] = {"configured": True, "connected": False, "message": "Remote endpoints must use HTTPS"}
                continue
            path = "/system_stats" if name == "comfyui" else "/api/tags"
            headers = {}
            if name == "comfyui" and (settings.comfyui_api_key or os.getenv("CREATOROS_COMFYUI_API_TOKEN", "") or os.getenv("CREATOROS_COMFYUI_API_KEY", "")).strip():
                headers["Authorization"] = "Bearer " + (settings.comfyui_api_key or os.getenv("CREATOROS_COMFYUI_API_TOKEN", "") or os.getenv("CREATOROS_COMFYUI_API_KEY", "")).strip()
            try:
                response = await client.get(base + path, headers=headers)
                results[name] = {"configured": True, "connected": response.is_success,
                                 "http_status": response.status_code,
                                 "message": "Connected" if response.is_success else "Service returned an error"}
            except httpx.HTTPError:
                results[name] = {"configured": True, "connected": False, "message": "Connection failed"}
    return {"mode": "free-only", "services": results,
            "note": "A connected ComfyUI server still needs compatible video models and a valid API-format workflow."}



@router.get("/comfyui/capabilities")
async def comfyui_capabilities():
    """Inspect ComfyUI's installed node types and model choices without submitting a job."""
    base = (settings.comfyui_base_url or os.getenv("CREATOROS_COMFYUI_BASE_URL", "")).strip().rstrip("/")
    if not base:
        return {"configured": False, "connected": False, "message": "ComfyUI endpoint is not configured"}
    parsed = urlparse(base)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(400, "Invalid ComfyUI endpoint URL")
    if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise HTTPException(400, "Remote ComfyUI endpoints must use HTTPS")
    headers = {}
    token = (settings.comfyui_api_key or os.getenv("CREATOROS_COMFYUI_API_TOKEN", "") or os.getenv("CREATOROS_COMFYUI_API_KEY", "")).strip()
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(15.0, connect=5.0), follow_redirects=False) as client:
            response = await client.get(base + "/object_info", headers=headers)
            response.raise_for_status()
            nodes = response.json()
    except httpx.HTTPError:
        raise HTTPException(502, "Could not inspect ComfyUI node metadata")
    if not isinstance(nodes, dict):
        raise HTTPException(502, "ComfyUI returned invalid node metadata")
    model_fields = {"ckpt_name", "unet_name", "vae_name", "clip_name", "model_name"}
    model_choices = {}
    for node_name, node in nodes.items():
        if not isinstance(node, dict):
            continue
        required = (node.get("input") or {}).get("required") or {}
        for field_name, spec in required.items():
            if field_name in model_fields and isinstance(spec, (list, tuple)) and spec and isinstance(spec[0], list):
                choices = [str(value) for value in spec[0]]
                if choices:
                    model_choices[f"{node_name}.{field_name}"] = choices[:200]
    all_models = [model for choices in model_choices.values() for model in choices]
    lower_models = [model.lower() for model in all_models]
    video_families = {
        "wan": any("wan" in name for name in lower_models),
        "ltx": any("ltx" in name for name in lower_models),
        "hunyuan": any("hunyuan" in name for name in lower_models),
        "svd": any("svd" in name or "stable-video" in name for name in lower_models),
    }
    video_nodes = [name for name in nodes if any(token in name.lower() for token in ("video", "wan", "ltx", "hunyuan", "svd"))]
    return {
        "configured": True, "connected": True,
        "node_count": len(nodes), "video_related_nodes": video_nodes[:100],
        "model_choices": model_choices,
        "detected_video_model_families": [name for name, found in video_families.items() if found],
        "ready_for_video_generation": any(video_families.values()) and bool(video_nodes),
        "warning": "Detection is heuristic. A compatible workflow, custom nodes, VRAM and model dependencies still need validation."
    }

@router.post("/tts", status_code=202)
async def free_tts(payload: FreeTTSRequest):
    try:
        return await submit_free_tts(payload.text, payload.language, payload.voice)
    except FreeToolError as exc:
        status = 429 if "quota" in str(exc).lower() else 502
        raise HTTPException(status, str(exc))


@router.get("/tts/{job_uuid}")
async def free_tts_result(job_uuid: str):
    try:
        return await get_free_tts_result(job_uuid)
    except FreeToolError as exc:
        raise HTTPException(502, str(exc))


@router.get("/assets/polyhaven")
async def free_polyhaven_assets(asset_type: str = "all", categories: str | None = None):
    try:
        return await search_polyhaven_assets(asset_type, categories)
    except FreeToolError as exc:
        raise HTTPException(502, str(exc))


# The table is registered before the app lifespan calls Base.metadata.create_all().
def _utcnow():
    return datetime.now(timezone.utc)


class FreeGpuJob(Base):
    __tablename__ = "free_gpu_jobs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    prompt: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True)
    seconds: Mapped[int] = mapped_column(Integer, default=2)
    worker_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result_data: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class GpuWorkerCredential(Base):
    __tablename__ = "free_gpu_worker_credentials"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    active: Mapped[bool] = mapped_column(default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class GpuJobRequest(BaseModel):
    prompt: str = Field(min_length=12, max_length=1200)
    seconds: int = Field(default=2, ge=1, le=2)


def _gpu_job_json(job):
    return {
        "id": job.id, "prompt": job.prompt, "status": job.status,
        "seconds": job.seconds, "error": job.error,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "video_url": f"/free-tools/gpu/jobs/{job.id}/video" if job.status == "completed" else None,
    }


def _owner_for_worker_token(request: Request) -> bool:
    supplied = request.headers.get("X-CreatorOS-Key", "")
    key = settings.api_key
    key_ok = bool(key and key != "change-me" and supplied and secrets.compare_digest(supplied, key))
    from creatoros.main import SESSION_COOKIE, _valid_session
    return key_ok or _valid_session(request.cookies.get(SESSION_COOKIE, "")) == "owner"


async def _check_gpu_worker(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "GPU worker token is required")
    raw = auth[7:].strip()
    if len(raw) < 32 or len(raw) > 256:
        raise HTTPException(401, "Invalid GPU worker token")
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    async with SessionLocal() as db:
        credential = await db.scalar(select(GpuWorkerCredential).where(
            GpuWorkerCredential.token_hash == digest, GpuWorkerCredential.active.is_(True)
        ))
        if not credential:
            raise HTTPException(401, "Invalid or revoked GPU worker token")
        return credential.id


@router.post("/gpu/worker-token")
async def issue_gpu_worker_token(request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can issue a GPU worker token")
    token = secrets.token_urlsafe(40)
    digest = hashlib.sha256(token.encode("utf-8")).hexdigest()
    async with SessionLocal() as db:
        await db.execute(update(GpuWorkerCredential).where(GpuWorkerCredential.active.is_(True)).values(active=False))
        db.add(GpuWorkerCredential(id=str(uuid4()), token_hash=digest, active=True))
        await db.commit()
    return {"token": token, "warning": "Shown once. Add it to Kaggle Secrets as CREATOROS_GPU_WORKER_TOKEN. Issuing a new token revokes the previous one."}


@router.post("/gpu/jobs", status_code=202)
async def create_gpu_job(payload: GpuJobRequest, request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can submit GPU jobs")
    job = FreeGpuJob(id=str(uuid4()), prompt=payload.prompt.strip(), seconds=payload.seconds, status="queued")
    async with SessionLocal() as db:
        # Keep only the five newest completed clips in the free database tier.
        old_clips = list((await db.scalars(
            select(FreeGpuJob).where(FreeGpuJob.status == "completed")
            .order_by(FreeGpuJob.created_at.desc()).offset(5)
        )).all())
        for old in old_clips:
            old.result_data = None
            old.status = "expired"
            old.error = "Video expired: free-mode retention keeps the five newest completed clips."
        db.add(job)
        await db.commit()
        await db.refresh(job)
        return _gpu_job_json(job)


@router.get("/gpu/jobs")
async def list_gpu_jobs(request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can view GPU jobs")
    async with SessionLocal() as db:
        rows = list((await db.scalars(select(FreeGpuJob).order_by(FreeGpuJob.created_at.desc()).limit(20))).all())
        return {"jobs": [_gpu_job_json(job) for job in rows]}


@router.get("/gpu/jobs/{job_id}")
async def get_gpu_job(job_id: str, request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can view GPU jobs")
    async with SessionLocal() as db:
        job = await db.get(FreeGpuJob, job_id)
        if not job:
            raise HTTPException(404, "GPU job not found")
        return _gpu_job_json(job)


@router.get("/gpu/jobs/{job_id}/video")
async def get_gpu_job_video(job_id: str, request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can download GPU results")
    async with SessionLocal() as db:
        job = await db.get(FreeGpuJob, job_id)
        if not job or job.status != "completed" or not job.result_data:
            raise HTTPException(404, "Completed video not found")
        video = bytes(job.result_data)
    return StreamingResponse(BytesIO(video), media_type="video/mp4",
        headers={"Content-Disposition": f'attachment; filename="creatoros-{job_id}.mp4"'})


@router.post("/gpu/worker/claim")
async def claim_gpu_job(request: Request):
    worker_id = await _check_gpu_worker(request)
    async with SessionLocal() as db:
        stale_before = _utcnow() - timedelta(hours=12)
        await db.execute(update(FreeGpuJob).where(
            FreeGpuJob.status == "running", FreeGpuJob.updated_at < stale_before
        ).values(status="queued", worker_id=None, error="Requeued after expired worker session"))
        job = await db.scalar(select(FreeGpuJob).where(FreeGpuJob.status == "queued")
            .order_by(FreeGpuJob.created_at).with_for_update(skip_locked=True).limit(1))
        if not job:
            await db.commit()
            return {"job": None, "message": "No queued jobs"}
        job.status, job.worker_id, job.error = "running", worker_id, None
        job.updated_at = _utcnow()
        await db.commit()
        return {"job": {"id": job.id, "prompt": job.prompt, "seconds": job.seconds,
            "width": 832, "height": 480, "frames": 49, "fps": 24, "steps": 12,
            "model": "Wan2.2-TI2V-5B"}}


@router.post("/gpu/worker/jobs/{job_id}/complete")
async def complete_gpu_job(job_id: str, request: Request):
    worker_id = await _check_gpu_worker(request)
    if request.headers.get("content-type", "").split(";")[0].lower() != "video/mp4":
        raise HTTPException(415, "Worker must upload an MP4 video")
    video = await request.body()
    if not video or len(video) > 35 * 1024 * 1024:
        raise HTTPException(413, "Video must be between 1 byte and 35 MB")
    async with SessionLocal() as db:
        job = await db.get(FreeGpuJob, job_id)
        if not job or job.status != "running" or job.worker_id != worker_id:
            raise HTTPException(409, "Job is not owned by this worker")
        job.result_data, job.status, job.error = video, "completed", None
        job.updated_at = _utcnow()
        await db.commit()
    return {"id": job_id, "status": "completed", "bytes": len(video)}


@router.post("/gpu/worker/jobs/{job_id}/fail")
async def fail_gpu_job(job_id: str, payload: dict, request: Request):
    worker_id = await _check_gpu_worker(request)
    async with SessionLocal() as db:
        job = await db.get(FreeGpuJob, job_id)
        if not job or job.status != "running" or job.worker_id != worker_id:
            raise HTTPException(409, "Job is not owned by this worker")
        job.status, job.error = "failed", str(payload.get("error", "Worker failed"))[:2000]
        job.updated_at = _utcnow()
        await db.commit()
    return {"id": job_id, "status": "failed"}
