"""Free-only CreatorOS entrypoint for the production-hardening branch.

The normal app retains its existing owner/session authentication middleware.
This outer policy disables paid cloud model/research/provider routes while
keeping local ComfyUI and the public free-tools endpoints available to signed-in users.
"""
from fastapi import Request
from fastapi.responses import JSONResponse

from creatoros.main import app
from creatoros.free_tools_router import router as free_tools_router

BLOCKED_PREFIXES = (
    "/mcp/",
    "/ai/",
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
    if path.startswith("/projects/") and path.endswith(BLOCKED_SHOT_SUFFIXES):
        return JSONResponse(
            status_code=403,
            content={"error": "Paid shot generation is disabled in free-only mode."},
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
    return await call_next(request)


app.include_router(free_tools_router)
