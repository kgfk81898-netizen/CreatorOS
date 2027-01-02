"""Free-only CreatorOS app entry point.

Run with: uvicorn creatoros.free_app:app
Paid provider routes and the generic MCP gateway are blocked in this deployment.
"""
from fastapi import Request
from fastapi.responses import JSONResponse

from creatoros.main import app
from creatoros.free_tools_router import router as free_tools_router

PAID_OR_UNRESTRICTED_PATHS = (
    "/integrations/meshy/",
    "/mcp/",
)
PAID_SHOT_SUFFIXES = ("/generate", "/generation", "/approve-generation")
FREE_INTEGRATIONS = {"comfyui", "ollama", "ffmpeg", "blender", "godot", "unreal_engine", "unity", "poly_haven"}

@app.middleware("http")
async def enforce_free_only_mode(request: Request, call_next):
    path = request.url.path
    if any(path.startswith(prefix) for prefix in PAID_OR_UNRESTRICTED_PATHS) or (path.startswith("/projects/") and path.endswith(PAID_SHOT_SUFFIXES)):
        return JSONResponse(
            status_code=403,
            content={
                "error": "This CreatorOS deployment is free-only.",
                "detail": "Paid-provider and unrestricted MCP routes are disabled. Use the free tools and your own local ComfyUI/Ollama services.",
            },
        )
    if path == "/integrations" and request.method == "GET":
        from creatoros.integrations import list_integrations
        items = [item for item in list_integrations() if item["id"] in FREE_INTEGRATIONS]
        return JSONResponse({"count": len(items), "integrations": items,
                             "note": "Free/local integrations only. Paid remote providers are hidden and blocked."})
    if path.startswith("/integrations/"):
        parts = path.split("/")
        integration_id = parts[2] if len(parts) > 2 else ""
        if integration_id not in FREE_INTEGRATIONS:
            return JSONResponse(status_code=403, content={"error": "This integration is not available in free-only mode."})
    return await call_next(request)

app.include_router(free_tools_router)
