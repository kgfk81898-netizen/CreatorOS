"""Owner-only routes for generating and storing the first free cloud video."""
import asyncio
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from creatoros.db import SessionLocal
from creatoros.free_tools_router import FreeGpuJob, _gpu_job_json, _owner_for_worker_token
from creatoros.hf_video_provider import (
    HuggingFaceVideoError,
    generate_video,
    provider_status,
)

router = APIRouter(prefix="/free-tools/hf-video", tags=["Free video generation"])


class HuggingFaceVideoRequest(BaseModel):
    prompt: str = Field(min_length=12, max_length=1200)


@router.get("/provider")
async def hf_video_provider(request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can use free cloud video generation")
    return provider_status()


@router.post("/generate", status_code=202)
async def generate_hf_video(payload: HuggingFaceVideoRequest, request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can generate cloud videos")
    try:
        video = await asyncio.to_thread(generate_video, payload.prompt)
    except HuggingFaceVideoError as exc:
        message = str(exc)
        status = 429 if "quota" in message.lower() or "busy" in message.lower() else 502
        raise HTTPException(status, message) from exc

    job = FreeGpuJob(
        id=str(uuid4()),
        prompt=payload.prompt.strip(),
        status="completed",
        seconds=2,
        result_data=video,
        error=None,
    )
    async with SessionLocal() as db:
        # Keep the same five-clip retention policy as the Kaggle worker.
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
    return {
        **_gpu_job_json(job),
        "provider": "huggingface-zerogpu-wan22",
        "message": "Generated MP4 stored in CreatorOS.",
    }
