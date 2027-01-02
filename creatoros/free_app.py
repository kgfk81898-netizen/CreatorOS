"""Free-only ASGI wrapper around the production CreatorOS application.

The core app is mounted rather than mutated, preserving its own authentication,
lifespan, and test isolation. The outer policy blocks paid routes before dispatch.
"""
import secrets

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import creatoros.main as main_module
from creatoros.config import settings
from creatoros.free_tools_router import router as free_tools_router
from creatoros.free_ai_router import router as free_ai_router\nfrom creatoros.hf_video_router import router as hf_video_router

main_app = main_module.app

# Disable the remote LiteLLM gateway in this free-only process. The shared runner
# will then select local Ollama when configured, or report that no real model is ready.
settings.litellm_base_url = ""
settings.litellm_api_key = ""
app = FastAPI(lifespan=main_app.router.lifespan_context)

BLOCKED_PREFIXES = (
    "/mcp/",
    "/research/",
    "/integrations/meshy/",
    "/integrations/fal/",
    "/integrations/runway/",
    "/integrations/luma/",
    "/integrations/minimax/",
    "/integrations/elevenlabs/",
    "/integrations/sync_labs/",
    "/integrations/tripo/",
)
BLOCKED_SHOT_SUFFIXES = ("/generate", "/generation", "/approve-generation")
FREE_INTEGRATIONS = {
    "comfyui", "ollama", "ffmpeg", "blender", "godot",
    "unreal_engine", "unity", "poly_haven",
}


@app.middleware("http")
async def enforce_free_only_mode(request: Request, call_next):
    path = request.url.path
    if any(path.startswith(prefix) for prefix in BLOCKED_PREFIXES):
        return JSONResponse(
            status_code=403,
            content={
                "error": "This CreatorOS deployment is free-only.",
                "detail": "Paid cloud-model, research, provider and unrestricted MCP routes are disabled.",
            },
        )
    if path.startswith("/ai/") and path != "/ai/creative-assistant":
        return JSONResponse(status_code=403, content={"error": "Cloud AI endpoints are disabled in free-only mode."})
    if path.startswith("/projects/") and path.endswith(BLOCKED_SHOT_SUFFIXES):
        return JSONResponse(
            status_code=403,
            content={"error": "This CreatorOS deployment is free-only.", "detail": "Paid shot generation is disabled."},
        )
    if path == "/integrations" and request.method == "GET":
        from creatoros.integrations import list_integrations
        items = [item for item in list_integrations() if item["id"] in FREE_INTEGRATIONS]
        return JSONResponse({
            "count": len(items),
            "integrations": items,
            "note": "Free/local integrations only. Paid remote providers are hidden and blocked.",
        })
    if path.startswith("/integrations/"):
        parts = path.split("/")
        integration_id = parts[2] if len(parts) > 2 else ""
        if integration_id not in FREE_INTEGRATIONS:
            return JSONResponse(
                status_code=403,
                content={"error": "This integration is not available in free-only mode."},
            )
    if path.startswith("/free-tools/gpu/worker/"):
        # Worker endpoints authenticate with a dedicated revocable bearer token.
        return await call_next(request)
    if path.startswith("/free-tools/") or path == "/free-tools":
        if main_module.settings.environment.lower() in {"production", "staging"}:
            supplied = request.headers.get("X-CreatorOS-Key", "")
            key = main_module.settings.api_key
            owner_ok = bool(key and key != "change-me" and supplied and secrets.compare_digest(supplied, key))
            subject = main_module._valid_session(request.cookies.get(main_module.SESSION_COOKIE, ""))
            if not owner_ok and not subject:
                return JSONResponse(status_code=401, content={"detail": "Sign in to CreatorOS to continue"})
            if subject and subject != "owner" and not owner_ok:
                async with main_module.SessionLocal() as db:
                    account = await db.get(main_module.User, subject)
                    if not account or not account.is_active:
                        return JSONResponse(status_code=401, content={"detail": "Account is inactive or no longer exists"})
    return await call_next(request)


app.include_router(free_tools_router)
app.include_router(free_ai_router)\napp.include_router(hf_video_router)
app.mount("/", main_app)
