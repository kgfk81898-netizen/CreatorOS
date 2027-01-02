"""Owner-only async routes for generating and storing free cloud video."""
import asyncio
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from creatoros.db import SessionLocal
from creatoros.free_tools_router import FreeGpuJob, _gpu_job_json, _owner_for_worker_token
from creatoros.hf_video_provider import HuggingFaceVideoError, generate_video, provider_status

router = APIRouter(prefix="/free-tools/hf-video", tags=["Free video generation"])


class HuggingFaceVideoRequest(BaseModel):
    prompt: str = Field(min_length=12, max_length=1200)


async def _run_video_job(job_id: str, prompt: str) -> None:
    """Run generation after the HTTP response; long GPU queues must not hold a request open."""
    async with SessionLocal() as db:
        job = await db.get(FreeGpuJob, job_id)
        if not job or job.status != "queued":
            return
        job.status = "running"
        await db.commit()

    try:
        video = await asyncio.to_thread(generate_video, prompt)
        async with SessionLocal() as db:
            job = await db.get(FreeGpuJob, job_id)
            if not job:
                return
            old_clips = list((await db.scalars(
                select(FreeGpuJob).where(
                    FreeGpuJob.status == "completed",
                    FreeGpuJob.id != job_id,
                ).order_by(FreeGpuJob.created_at.desc()).offset(4)
            )).all())
            for old in old_clips:
                old.result_data = None
                old.status = "expired"
                old.error = "Video expired: free-mode retention keeps the five newest completed clips."
            job.result_data = video
            job.status = "completed"
            job.error = None
            await db.commit()
    except HuggingFaceVideoError as exc:
        async with SessionLocal() as db:
            job = await db.get(FreeGpuJob, job_id)
            if job:
                job.status = "failed"
                job.error = str(exc)[:1800]
                await db.commit()
    except Exception:
        async with SessionLocal() as db:
            job = await db.get(FreeGpuJob, job_id)
            if job:
                job.status = "failed"
                job.error = "Unexpected error while generating the video. Try again later."
                await db.commit()


@router.get("/provider")
async def hf_video_provider(request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can use free cloud video generation")
    return provider_status()


@router.post("/generate", status_code=202)
async def generate_hf_video(
    payload: HuggingFaceVideoRequest,
    request: Request,
    background_tasks: BackgroundTasks,
):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can generate cloud videos")
    job = FreeGpuJob(
        id=str(uuid4()),
        prompt=payload.prompt.strip(),
        status="queued",
        seconds=2,
        result_data=None,
        error=None,
    )
    async with SessionLocal() as db:
        db.add(job)
        await db.commit()
        await db.refresh(job)
    background_tasks.add_task(_run_video_job, job.id, job.prompt)
    return {
        **_gpu_job_json(job),
        "provider": "huggingface-zerogpu-wan22",
        "message": "Video job queued. Generation runs in the background.",
    }


@router.get("/jobs/{job_id}")
async def get_hf_video_job(job_id: str, request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can view cloud video jobs")
    async with SessionLocal() as db:
        job = await db.get(FreeGpuJob, job_id)
        if not job:
            raise HTTPException(404, "Video job not found")
        return {
            **_gpu_job_json(job),
            "provider": "huggingface-zerogpu-wan22",
        }
