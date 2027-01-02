"""Owner-authenticated API for the free AI provider pool."""
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from creatoros.free_ai import generate_text, provider_status
from creatoros.free_tools_router import _owner_for_worker_token

router = APIRouter(prefix="/free-tools/ai", tags=["Free AI providers"])


class FreeAIChatRequest(BaseModel):
    prompt: str = Field(min_length=2, max_length=12000)
    system: str = Field(default="", max_length=4000)
    max_tokens: int = Field(default=1600, ge=64, le=3000)


@router.get("/providers")
async def free_ai_providers(request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can inspect configured AI providers")
    providers = provider_status()
    return {
        "policy": "free-only",
        "providers": providers,
        "ready_count": sum(1 for item in providers if item["configured"]),
        "note": "Only configured credentials are used. Provider fallback never switches to paid models.",
    }


@router.post("/chat")
async def free_ai_chat(payload: FreeAIChatRequest, request: Request):
    if not _owner_for_worker_token(request):
        raise HTTPException(403, "Only the CreatorOS owner can use the free AI provider pool")
    try:
        return await generate_text(payload.prompt, payload.system, payload.max_tokens)
    except RuntimeError as exc:
        message = str(exc)
        status = 503 if message.startswith("No free AI provider") else 502
        raise HTTPException(status, message)
