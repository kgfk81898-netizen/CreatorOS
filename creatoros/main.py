from contextlib import asynccontextmanager
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from uuid import uuid4
import secrets
from fastapi import FastAPI, HTTPException, Header, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from creatoros.db import SessionLocal, init_db
from creatoros.models import Project, ProductionTask, User, ProductionWorkspace, ProductionWorkspaceRevision
from creatoros.models_media import Scene, Shot, Character, ReferenceAsset, Location, Prop
from creatoros.runner import WorkflowRunner, run_ready_batch
from creatoros.workflow import create_feature_pipeline
from creatoros.config import settings
from creatoros.integrations import list_integrations, get_integration
from creatoros.mcp_gateway import (MCPGatewayError, list_mcp_servers, discover_mcp_tools, call_mcp_tool)

runner = WorkflowRunner()

@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.environment.lower() in {"production", "staging"}:
        if not settings.api_key or settings.api_key == "change-me" or len(settings.api_key) < 32:
            raise RuntimeError("Production requires a CREATOROS_API_KEY with at least 32 characters")
        if settings.database_url.startswith("sqlite"):
            raise RuntimeError("Production requires persistent PostgreSQL; SQLite is only supported for local development")
    await init_db()
    yield

app = FastAPI(title="CreatorOS API", version="0.3.0", lifespan=lifespan)


SESSION_COOKIE = "creatoros_session"
SESSION_TTL_SECONDS = 12 * 60 * 60


def _session_signature(subject: str, expires_at: str) -> str:
    import hashlib, hmac
    return hmac.new(settings.api_key.encode("utf-8"), f"{subject}.{expires_at}".encode("ascii"), hashlib.sha256).hexdigest()


def _make_session(subject: str) -> str:
    import time
    expires_at = str(int(time.time()) + SESSION_TTL_SECONDS)
    return f"{subject}.{expires_at}.{_session_signature(subject, expires_at)}"


def _valid_session(token: str) -> str | None:
    import hmac, time
    try:
        subject, expires_at, signature = token.split(".", 2)
        if not subject or not expires_at.isdigit() or int(expires_at) < int(time.time()):
            return None
        return subject if hmac.compare_digest(signature, _session_signature(subject, expires_at)) else None
    except (ValueError, TypeError):
        return None


def _password_hash(password: str, salt: bytes | None = None) -> str:
    import hashlib, os
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 310000)
    return salt.hex() + "$" + digest.hex()


def _password_ok(password: str, encoded: str) -> bool:
    import hmac
    try:
        salt_hex, digest_hex = encoded.split("$", 1)
        candidate = _password_hash(password, bytes.fromhex(salt_hex)).split("$", 1)[1]
        return hmac.compare_digest(candidate, digest_hex)
    except (ValueError, TypeError):
        return False


@app.middleware("http")
async def protect_private_api(request: Request, call_next):
    """Authenticate owner API-key sessions and ordinary user accounts."""
    path = request.url.path
    if path in {"/", "/health", "/auth/session", "/auth/register", "/auth/login"} or path.startswith("/static/"):
        return await call_next(request)
    if settings.environment.lower() not in {"production", "staging"}:
        return await call_next(request)
    supplied = request.headers.get("X-CreatorOS-Key", "")
    owner_ok = bool(settings.api_key and settings.api_key != "change-me" and supplied and secrets.compare_digest(supplied, settings.api_key))
    user_id = _valid_session(request.cookies.get(SESSION_COOKIE, ""))
    if not owner_ok and not user_id:
        return JSONResponse(status_code=401, content={"detail": "Sign in to CreatorOS to continue"})
    owner_session = user_id == "owner"
    if user_id and not owner_session:
        async with SessionLocal() as db:
            account = await db.get(User, user_id)
            if not account or not account.is_active:
                return JSONResponse(status_code=401, content={"detail": "Account is inactive or no longer exists"})
    is_owner = bool(owner_ok or owner_session)
    effective_user_id = None if is_owner else user_id
    request.state.user_id = effective_user_id
    request.state.is_owner = is_owner

    # Provider gateways, model administration and MCP tool execution can incur
    # costs or expose infrastructure capabilities. Keep them owner-only.
    owner_only_prefixes = ("/ai/", "/research/", "/mcp/")
    # Only the read-only integration catalogue and individual catalogue entries
    # are available to signed-in users. Every provider operation/status/history
    # endpoint remains owner-only until per-user quotas and billing are implemented.
    public_integration_reads = {"/integrations"}
    is_catalogue_detail = path.startswith("/integrations/") and path.count("/") == 2 and request.method == "GET"
    is_provider_operation = path.startswith("/integrations/") and path not in public_integration_reads and not is_catalogue_detail
    if not is_owner and (path.startswith(owner_only_prefixes) or is_provider_operation):
        return JSONResponse(status_code=403, content={"detail": "Owner privileges are required for this operation"})

    if effective_user_id and request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin", "")
        if not origin or origin.rstrip("/") != str(request.base_url).rstrip("/"):
            return JSONResponse(status_code=403, content={"detail": "Cross-origin request blocked"})
    if effective_user_id and path.startswith("/projects/"):
        project_id = path.split("/")[2] if len(path.split("/")) > 2 else ""
        if project_id:
            async with SessionLocal() as db:
                project = await db.get(Project, project_id)
                if not project or project.owner_id != effective_user_id:
                    return JSONResponse(status_code=404, content={"detail": "Project not found"})
    return await call_next(request)

app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse("static/index.html")

class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    brief: str = ""
    format: str = "feature_film"
    target_minutes: int = Field(default=90, ge=1, le=300)
    visual_style: str = "cinematic_3d"

def project_json(p: Project):
    return {"id": p.id, "title": p.title, "brief": p.brief, "format": p.format,
            "target_minutes": p.target_minutes, "visual_style": p.visual_style, "status": p.status}

def task_json(t: ProductionTask):
    return {"id": t.id, "key": t.key, "agent_role": t.agent_role, "title": t.title,
            "status": t.status, "depends_on": t.depends_on, "attempts": t.attempts,
            "checkpoint": t.checkpoint, "output_data": t.output_data, "error": t.error}

class AccountRequest(BaseModel):
    email: str = Field(min_length=5, max_length=320)
    password: str = Field(min_length=10, max_length=128)

class AuthSessionRequest(BaseModel):
    api_key: str = Field(min_length=32, max_length=512)


@app.post("/auth/session")
async def create_owner_session(payload: AuthSessionRequest, response: Response):
    if not settings.api_key or settings.api_key == "change-me":
        raise HTTPException(503, "CreatorOS owner authentication is not configured")
    if not secrets.compare_digest(payload.api_key, settings.api_key):
        raise HTTPException(401, "Invalid owner credentials")
    _set_session_cookie(response, "owner")
    return {"authenticated": True, "role": "owner", "expires_in": SESSION_TTL_SECONDS}


def _set_session_cookie(response: Response, subject: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE, value=_make_session(subject), max_age=SESSION_TTL_SECONDS,
        httponly=True, secure=True, samesite="lax", path="/",
    )


@app.post("/auth/register", status_code=201)
async def register_account(payload: AccountRequest, response: Response):
    import re
    email = payload.email.strip().lower()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", email):
        raise HTTPException(422, "Enter a valid email address")
    if not settings.public_signup_enabled:
        raise HTTPException(403, "Public registration is not enabled yet")
    async with SessionLocal() as db:
        if await db.scalar(select(User).where(User.email == email)):
            raise HTTPException(409, "An account with this email already exists")
        user = User(id=str(uuid4()), email=email, password_hash=_password_hash(payload.password), role="user")
        db.add(user)
        await db.commit()
        _set_session_cookie(response, user.id)
        return {"authenticated": True, "user": {"id": user.id, "email": user.email, "role": user.role}}


@app.post("/auth/login")
async def login_account(payload: AccountRequest, response: Response):
    email = payload.email.strip().lower()
    async with SessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == email))
        if not user or not user.is_active or not _password_ok(payload.password, user.password_hash):
            raise HTTPException(401, "Email or password is incorrect")
        _set_session_cookie(response, user.id)
        return {"authenticated": True, "user": {"id": user.id, "email": user.email, "role": user.role}}


@app.get("/auth/session")
async def auth_session_status(request: Request):
    subject = _valid_session(request.cookies.get(SESSION_COOKIE, ""))
    if subject == "owner":
        return {"authenticated": True, "role": "owner"}
    if subject:
        async with SessionLocal() as db:
            user = await db.get(User, subject)
            if user and user.is_active:
                return {"authenticated": True, "user": {"id": user.id, "email": user.email, "role": user.role}}
    return {"authenticated": False}


@app.delete("/auth/session")
async def delete_auth_session(response: Response):
    response.delete_cookie(key=SESSION_COOKIE, path="/", secure=True, httponly=True, samesite="lax")
    return {"authenticated": False}


@app.get("/health")
async def health():
    return {"status": "ok", "service": "creatoros-api"}

@app.get("/integrations")
async def integrations(category: str | None = None):
    """Discover supported game, film, AI and asset integrations."""
    return {
        "count": len(list_integrations(category)),
        "integrations": list_integrations(category),
        "note": "Catalog/configuration status only; configured credentials do not prove end-to-end connectivity.",
    }

@app.get("/integrations/{integration_id}")
async def integration_detail(integration_id: str):
    item = get_integration(integration_id)
    if not item:
        raise HTTPException(404, "Integration not found")
    return item

class ResearchSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=600)
    count: int = Field(default=10, ge=1, le=20)
    country: str = Field(default="CA", min_length=2, max_length=2, pattern="^[A-Za-z]{2}$")
    search_lang: str = Field(default="en", min_length=2, max_length=8, pattern="^[A-Za-z-]+$")
    freshness: str | None = Field(default=None, pattern="^(pd|pw|pm|py)$")


@app.get("/ai/models")
async def ai_models(x_creatoros_key: str | None = Header(default=None)):
    """Report configured model runtimes without exposing credentials or claiming reachability."""
    _check_mcp_api_key(x_creatoros_key)
    rows = [
        {
            "id": "litellm",
            "provider": "LiteLLM",
            "model": settings.litellm_model or None,
            "task_model_aliases": {
                "research": settings.litellm_model_research or None,
                "writing": settings.litellm_model_writing or None,
                "creative": settings.litellm_model_creative or None,
                "planning": settings.litellm_model_planning or None,
                "review": settings.litellm_model_review or None,
                "visual": settings.litellm_model_visual or None,
                "environment": settings.litellm_model_environment or None,
                "animation": settings.litellm_model_animation or None,
                "audio": settings.litellm_model_audio or None,
            },
            "configured": bool(settings.litellm_base_url.strip() and settings.litellm_model.strip()),
            "credential_configured": bool(settings.litellm_api_key.strip()),
            "capabilities": ["text_generation", "structured_json", "multi_provider_gateway"],
            "verification": "configuration_only",
        },
        {
            "id": "ollama",
            "provider": "Ollama",
            "model": settings.ollama_model,
            "configured": bool(settings.ollama_base_url.strip()),
            "credential_configured": True,
            "capabilities": ["local_text_generation", "structured_json"],
            "verification": "configuration_only",
        },
        {
            "id": "mock",
            "provider": "Deterministic Mock",
            "model": "mock",
            "configured": not bool(
                settings.litellm_base_url.strip() and settings.litellm_model.strip()
            ) and not bool(settings.ollama_base_url.strip()),
            "credential_configured": True,
            "capabilities": ["workflow_testing"],
            "verification": "local_fallback",
        },
    ]
    selected = (
        "litellm" if rows[0]["configured"]
        else "ollama" if rows[1]["configured"]
        else "mock"
    )
    return {
        "selected_provider": selected,
        "selection_policy": "LiteLLM when configured, otherwise Ollama, otherwise deterministic mock",
        "models": rows,
        "note": "Configured does not mean reachable; runtime health checks are a separate step.",
    }


@app.get("/ai/models/health")
async def ai_models_health(x_creatoros_key: str | None = Header(default=None)):
    """Actively check configured model gateways without generating billable output."""
    _check_mcp_api_key(x_creatoros_key)
    import httpx

    checks = []
    timeout = httpx.Timeout(8, connect=3)
    if settings.litellm_base_url.strip() and settings.litellm_model.strip():
        base = settings.litellm_base_url.rstrip("/")
        url = f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models"
        headers = {"Accept": "application/json"}
        if settings.litellm_api_key.strip():
            headers["Authorization"] = f"Bearer {settings.litellm_api_key.strip()}"
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                data = response.json()
            models = data.get("data", []) if isinstance(data, dict) else []
            checks.append({
                "provider": "litellm",
                "reachable": True,
                "configured_model": settings.litellm_model,
                "available_model_count": len(models) if isinstance(models, list) else None,
            })
        except (httpx.HTTPError, ValueError):
            checks.append({
                "provider": "litellm", "reachable": False,
                "configured_model": settings.litellm_model,
                "error": "Gateway health check failed; inspect gateway logs and credentials.",
            })
    if settings.ollama_base_url.strip():
        url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                response = await client.get(url)
                response.raise_for_status()
                data = response.json()
            models = data.get("models", []) if isinstance(data, dict) else []
            checks.append({
                "provider": "ollama",
                "reachable": True,
                "configured_model": settings.ollama_model,
                "available_model_count": len(models) if isinstance(models, list) else None,
            })
        except (httpx.HTTPError, ValueError):
            checks.append({
                "provider": "ollama", "reachable": False,
                "configured_model": settings.ollama_model,
                "error": "Ollama health check failed; verify the worker URL and model runtime.",
            })
    return {
        "checks": checks,
        "all_reachable": bool(checks) and all(item["reachable"] for item in checks),
        "note": "Health checks do not generate content or consume model inference tokens.",
    }


@app.post("/research/context")
async def research_context(
    payload: ResearchSearchRequest,
    x_creatoros_key: str | None = Header(default=None),
):
    """Retrieve Brave's extracted web context for grounded AI research."""
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.research_provider import BraveSearchProvider, ResearchProviderError
    try:
        return await BraveSearchProvider().context(payload.query)
    except ResearchProviderError as exc:
        message = str(exc)
        status = 503 if "Set CREATOROS_BRAVE" in message else 502
        raise HTTPException(status, message)


@app.post("/research/search")
async def research_search(
    payload: ResearchSearchRequest,
    x_creatoros_key: str | None = Header(default=None),
):
    """Search the public web and return source metadata; does not fetch page bodies."""
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.research_provider import BraveSearchProvider, ResearchProviderError
    try:
        return await BraveSearchProvider().search(
            payload.query,
            count=payload.count,
            country=payload.country,
            search_lang=payload.search_lang,
            freshness=payload.freshness,
        )
    except ResearchProviderError as exc:
        message = str(exc)
        status = 503 if "Set CREATOROS_BRAVE" in message else 502
        raise HTTPException(status, message)


def _check_mcp_api_key(x_creatoros_key: str | None) -> None:
    # In staging/production, the global middleware has already validated either
    # the legacy header or the signed HttpOnly browser session.
    if settings.environment.lower() in {"production", "staging"}:
        return
    # Keep explicit header validation in local development, where the global
    # production middleware is intentionally disabled.
    if not settings.api_key or settings.api_key == "change-me":
        raise HTTPException(503, "Set a strong CREATOROS_API_KEY before enabling MCP routes")
    if not x_creatoros_key or not secrets.compare_digest(x_creatoros_key, settings.api_key):
        raise HTTPException(401, "A valid X-CreatorOS-Key header is required")


class MeshyTextTo3DRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    approved: bool = False
    ai_model: str = "meshy-7.5"
    should_texture: bool = True
    texture_model: str | None = "meshy-7"
    target_formats: list[str] = Field(default_factory=lambda: ["glb"], max_length=4)


@app.post("/integrations/meshy/text-to-3d", status_code=202)
async def meshy_text_to_3d(payload: MeshyTextTo3DRequest, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.meshy_provider import MeshyError, create_text_to_3d_task
    try:
        return await create_text_to_3d_task(**payload.model_dump())
    except MeshyError as exc:
        status = 502 if "timed out" in str(exc).lower() or "network error" in str(exc).lower() else 400
        raise HTTPException(status, str(exc))


@app.get("/integrations/meshy/tasks/{task_id}")
async def meshy_task_status(task_id: str, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.meshy_provider import MeshyError, get_meshy_task
    try:
        return await get_meshy_task(task_id)
    except MeshyError as exc:
        raise HTTPException(502, str(exc))


class ComfyRouterSubmitRequest(BaseModel):
    model_id: str = Field(min_length=3, max_length=180, pattern="^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    payload: dict = Field(min_length=1)
    approved: bool = False
    idempotency_key: str = Field(min_length=8, max_length=128, pattern="^[A-Za-z0-9._:-]+$")


@app.get("/integrations/comfy-router/models")
async def comfy_router_models(limit: int = 50, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfy_router_provider import ComfyRouterError, list_models
    try:
        return await list_models(limit=limit)
    except ComfyRouterError as exc:
        raise HTTPException(502, str(exc))


@app.get("/integrations/comfy-router/models/{provider}/{model}/schema")
async def comfy_router_model_schema(provider: str, model: str, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfy_router_provider import ComfyRouterError, get_model_schema
    try:
        return await get_model_schema(f"{provider}/{model}")
    except ComfyRouterError as exc:
        raise HTTPException(502, str(exc))


@app.post("/integrations/comfy-router/models/submit", status_code=202)
async def comfy_router_submit(payload: ComfyRouterSubmitRequest, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfy_router_provider import ComfyRouterError, submit_model
    try:
        return await submit_model(payload.model_id, payload.payload, approved=payload.approved,
                                  idempotency_key=payload.idempotency_key)
    except ComfyRouterError as exc:
        message = str(exc)
        status = 403 if "approval" in message.lower() else 502
        raise HTTPException(status, message)


@app.get("/integrations/comfy-router/models/{provider}/{model}/requests/{request_id}/status")
async def comfy_router_status(provider: str, model: str, request_id: str, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfy_router_provider import ComfyRouterError, get_request
    try:
        return await get_request(f"{provider}/{model}", request_id, collect=False)
    except ComfyRouterError as exc:
        raise HTTPException(502, str(exc))


@app.get("/integrations/comfy-router/models/{provider}/{model}/requests/{request_id}")
async def comfy_router_collect(provider: str, model: str, request_id: str, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfy_router_provider import ComfyRouterError, get_request
    try:
        return await get_request(f"{provider}/{model}", request_id, collect=True)
    except ComfyRouterError as exc:
        raise HTTPException(502, str(exc))


class ComfyUIWorkflowRequest(BaseModel):
    workflow: dict = Field(min_length=1)
    approved: bool = False


@app.post("/integrations/comfyui/workflows", status_code=202)
async def comfyui_submit_workflow(payload: ComfyUIWorkflowRequest, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfyui_provider import ComfyUIError, submit_workflow
    try:
        return await submit_workflow(payload.workflow, approved=payload.approved)
    except ComfyUIError as exc:
        status = 502 if "timed out" in str(exc).lower() or "connection failed" in str(exc).lower() else 400
        raise HTTPException(status, str(exc))


@app.get("/integrations/comfyui/queue")
async def comfyui_queue(x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfyui_provider import ComfyUIError, get_queue
    try:
        return await get_queue()
    except ComfyUIError as exc:
        raise HTTPException(502, str(exc))


@app.get("/integrations/comfyui/history/{prompt_id}")
async def comfyui_history(prompt_id: str, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    from creatoros.comfyui_provider import ComfyUIError, get_workflow_history
    try:
        return await get_workflow_history(prompt_id)
    except ComfyUIError as exc:
        raise HTTPException(502, str(exc))


class MCPToolCall(BaseModel):
    server_id: str = Field(min_length=1, max_length=80)
    tool_name: str = Field(min_length=1, max_length=160)
    arguments: dict = Field(default_factory=dict)
    approved: bool = False


@app.get("/mcp/servers")
async def mcp_servers(x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    try:
        return {"servers": list_mcp_servers()}
    except MCPGatewayError as exc:
        raise HTTPException(400, str(exc))


@app.get("/mcp/servers/{server_id}/tools")
async def mcp_server_tools(server_id: str, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    try:
        return {"server_id": server_id, "tools": await discover_mcp_tools(server_id)}
    except MCPGatewayError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, "MCP server discovery failed: " + str(exc)[:160])


@app.post("/mcp/tools/call")
async def mcp_tool_call(payload: MCPToolCall, x_creatoros_key: str | None = Header(default=None)):
    _check_mcp_api_key(x_creatoros_key)
    try:
        return await call_mcp_tool(
            payload.server_id, payload.tool_name, payload.arguments, approved=payload.approved
        )
    except MCPGatewayError as exc:
        status = 403 if "requires explicit approval" in str(exc) else 400
        raise HTTPException(status, str(exc))
    except Exception as exc:
        raise HTTPException(502, "MCP tool call failed; do not blindly retry side-effecting tools: " + str(exc)[:140])


class CreativeAssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    project_title: str = Field(default="", max_length=240)
    project_format: str = Field(default="feature_film", max_length=40)
    visual_style: str = Field(default="cinematic_3d", max_length=80)
    brief: str = Field(default="", max_length=12000)
    conversation: list[dict] = Field(default_factory=list, max_length=12)


@app.post("/ai/creative-assistant")
async def creative_assistant(payload: CreativeAssistantRequest):
    """Help users understand CreatorOS and develop a film idea through a real configured LLM."""
    from creatoros.runner import build_agent_provider
    provider = build_agent_provider()
    if provider.__class__.__name__ == "MockProvider":
        raise HTTPException(
            503,
            "المساعد الذكي غير متصل بعد. اربط LiteLLM أو Ollama في إعدادات الخادم؛ لن نعرض إجابات وهمية على أنها ذكاء اصطناعي."
        )
    history = []
    for item in payload.conversation[-10:]:
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and isinstance(content, str):
            history.append(f"{role}: {content[:3000]}")
    prompt = (
        "أنت المساعد الإبداعي والمرشد داخل CreatorOS، استوديو تطوير وصناعة الأفلام. "
        "تحدث بالعربية الواضحة، وكن عملياً وتعاونياً ولا تفرض قراراتك على الكاتب. "
        "اشرح للمستخدم كيف يستخدم المنصة عندما يسأل، ووجّهه إلى الخطوة المناسبة. "
        "عندما يطور فكرة فيلم، ساعده تدريجياً في بناء: الفكرة المحورية، النوع والنبرة، "
        "العالم، البطل وهدفه، الخصم أو القوة المضادة، الصراع، الرهان، التحول، النهاية، "
        "ثم logline وملخصاً ومعالجة ومخطط فصول ومشاهد وحوار عند الطلب. "
        "لا تكتب فيلماً كاملاً دفعة واحدة ما لم يطلب ذلك. اسأل سؤالاً واحداً محدداً في كل مرة "
        "إذا كانت هناك فجوة مهمة. لا تخترع موافقة المستخدم أو حقائق عن قصته. "
        "اجعل مخرجاتك قابلة للتحويل لاحقاً إلى مهام السيناريو والشخصيات واللوحات القصصية واللقطات. "
        "أعد JSON فقط بالمفاتيح: summary (رد حواري للمستخدم), deliverables (object يحوي brief_draft "
        "وlogline وgenre وtone وworld وprotagonist وconflict وstakes وending عند توفرها), "
        "decisions (array), assumptions (array), risks (array), next_actions (array). "
        "لا تدّعِ توليد فيديو أو صورة؛ هذا المساعد يطور النص والخطة فقط.\n\n"
        f"عنوان المشروع: {payload.project_title}\nالنوع: {payload.project_format}\n"
        f"التوجه البصري: {payload.visual_style}\nالموجز الحالي: {payload.brief}\n"
        f"المحادثة السابقة:\n{chr(10).join(history)}\n"
        f"رسالة المستخدم الحالية: {payload.message}"
    )
    try:
        result = await provider.generate(
            task_type="screenplay",
            prompt=prompt,
            options={"project_title": payload.project_title, "project_format": payload.project_format},
        )
    except Exception as exc:
        raise HTTPException(502, "تعذر على المساعد إكمال الرد. تحقق من اتصال نموذج اللغة ثم حاول مجدداً.") from exc
    if not isinstance(result, dict) or result.get("provider") == "mock":
        raise HTTPException(503, "نموذج الذكاء الاصطناعي غير متاح حالياً.")
    return {
        "provider": result.get("provider"),
        "model": result.get("model"),
        "reply": result.get("summary", ""),
        "deliverables": result.get("deliverables", {}),
        "decisions": result.get("decisions", []),
        "assumptions": result.get("assumptions", []),
        "risks": result.get("risks", []),
        "next_actions": result.get("next_actions", []),
        "status": "generated_for_human_review",
    }


@app.get("/agents")
async def agents():
    from creatoros.agents import AGENTS
    return [{"key": a.key, "title": a.title, "responsibility": a.responsibility} for a in AGENTS.values()]


class WorkspaceSaveRequest(BaseModel):
    expected_version: int = Field(ge=0)
    content: dict


def _workspace_json(row: ProductionWorkspace | None, project_id: str):
    if row is None:
        return {
            "project_id": project_id,
            "version": 0,
            "content": {
                "schema_version": 1,
                "active_department": "story",
                "story": {"logline": "", "treatment": "", "screenplay": ""},
                "characters": [],
                "locations": [],
                "scenes": [],
                "timeline": {"fps": 24, "tracks": []},
                "notes": [],
            },
            "updated_at": None,
        }
    return {
        "project_id": row.project_id,
        "version": row.version,
        "content": row.content,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
    }


@app.get("/projects/{project_id}/workspace")
async def get_production_workspace(project_id: str):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        row = await session.get(ProductionWorkspace, project_id)
        return _workspace_json(row, project_id)


@app.put("/projects/{project_id}/workspace")
async def save_production_workspace(project_id: str, payload: WorkspaceSaveRequest):
    import json
    encoded = json.dumps(payload.content, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode("utf-8")) > 1_000_000:
        raise HTTPException(413, "Workspace document exceeds the 1 MB limit")
    schema_version = payload.content.get("schema_version", 1)
    if schema_version != 1:
        raise HTTPException(422, "Unsupported workspace schema_version")
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        row = await session.get(ProductionWorkspace, project_id)
        current_version = row.version if row else 0
        if payload.expected_version != current_version:
            raise HTTPException(
                409,
                {"message": "Workspace changed since it was loaded; reload before saving.",
                 "expected_version": payload.expected_version, "current_version": current_version},
            )
        next_version = current_version + 1
        if row is None:
            row = ProductionWorkspace(project_id=project_id, version=next_version, content=payload.content)
            session.add(row)
        else:
            row.version = next_version
            row.content = payload.content
        session.add(ProductionWorkspaceRevision(
            id=str(uuid4()), project_id=project_id, version=next_version, content=payload.content
        ))
        await session.flush()
        old_revisions = (await session.scalars(
            select(ProductionWorkspaceRevision)
            .where(ProductionWorkspaceRevision.project_id == project_id)
            .order_by(ProductionWorkspaceRevision.version.desc())
            .offset(50)
        )).all()
        for revision in old_revisions:
            await session.delete(revision)
        await session.commit()
        await session.refresh(row)
        return _workspace_json(row, project_id)


@app.get("/projects/{project_id}/workspace/revisions")
async def list_workspace_revisions(project_id: str):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        rows = (await session.scalars(
            select(ProductionWorkspaceRevision)
            .where(ProductionWorkspaceRevision.project_id == project_id)
            .order_by(ProductionWorkspaceRevision.version.desc())
            .limit(50)
        )).all()
        return [{"version": r.version, "created_at": r.created_at.isoformat()} for r in rows]


@app.post("/projects/{project_id}/workspace/restore/{version}")
async def restore_workspace_revision(project_id: str, version: int):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        source = await session.scalar(
            select(ProductionWorkspaceRevision).where(
                ProductionWorkspaceRevision.project_id == project_id,
                ProductionWorkspaceRevision.version == version,
            )
        )
        if not source:
            raise HTTPException(404, "Workspace revision not found")
        row = await session.get(ProductionWorkspace, project_id)
        next_version = (row.version if row else 0) + 1
        restored_content = source.content
        if row is None:
            row = ProductionWorkspace(project_id=project_id, version=next_version, content=restored_content)
            session.add(row)
        else:
            row.version = next_version
            row.content = restored_content
        session.add(ProductionWorkspaceRevision(
            id=str(uuid4()), project_id=project_id, version=next_version, content=restored_content
        ))
        await session.commit()
        await session.refresh(row)
        return _workspace_json(row, project_id)


@app.post("/projects", status_code=201)
async def create_project(payload: ProjectCreate, request: Request):
    async with SessionLocal() as session:
        project = Project(id=str(uuid4()), owner_id=getattr(request.state, "user_id", None), **payload.model_dump())
        session.add(project)
        await session.flush()
        tasks = await create_feature_pipeline(session, project)
        await session.commit()
        return {"project": project_json(project), "tasks_created": len(tasks)}

@app.get("/projects")
async def list_projects(request: Request):
    async with SessionLocal() as session:
        query = select(Project).order_by(Project.created_at.desc())
        if getattr(request.state, "user_id", None):
            query = query.where(Project.owner_id == request.state.user_id)
        projects = (await session.scalars(query)).all()
        return [project_json(p) for p in projects]

@app.get("/projects/{project_id}")
async def get_project(project_id: str):
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        tasks = (await session.scalars(select(ProductionTask).where(ProductionTask.project_id == project_id))).all()
        return {"project": project_json(project), "tasks": [task_json(t) for t in tasks]}

@app.post("/projects/{project_id}/tasks/{task_id}/run")
async def run_task(project_id: str, task_id: str):
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task or task.project_id != project_id:
            raise HTTPException(404, "Task not found")
        try:
            await runner.run_one(session, task)
            await session.commit()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return task_json(task)

@app.post("/projects/{project_id}/tasks/{task_id}/approve")
async def approve_task(project_id: str, task_id: str):
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task or task.project_id != project_id:
            raise HTTPException(404, "Task not found")
        try:
            await runner.approve(session, task)
            await session.commit()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return task_json(task)

@app.post("/projects/{project_id}/run-ready")
async def run_ready_wave(project_id: str, max_parallel: int = 3, limit: int = 12):
    """Coordinate all currently-unblocked specialist departments as one production wave."""
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
    try:
        return await run_ready_batch(SessionLocal, project_id, max_parallel=max_parallel, limit=limit)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@app.post("/projects/{project_id}/run-next")
async def run_next(project_id: str):
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        task = await runner.next_ready(session, project_id)
        if not task:
            return {"message": "No ready tasks. Approve pending reviews or inspect failures.", "task": None}
        await runner.run_one(session, task)
        await session.commit()
        return task_json(task)

class SceneCreate(BaseModel):
    number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=240)
    synopsis: str = ""
    location: str = ""
    time_of_day: str = ""
    target_seconds: int = Field(default=120, ge=1, le=1800)

class ShotCreate(BaseModel):
    number: int = Field(ge=1)
    description: str = Field(min_length=1)
    duration_seconds: int = Field(default=6, ge=1, le=60)
    camera: str = ""
    shot_type: str = Field(default="master", max_length=40)
    framing: str = ""
    camera_angle: str = ""
    camera_movement: str = ""
    lens_mm: float | None = Field(default=None, gt=0, le=1000)
    aspect_ratio: str = "16:9"
    frame_rate: int = Field(default=24, ge=1, le=120)
    subject_blocking: str = ""
    action_beats: list[dict] = Field(default_factory=list)
    dialogue: str = ""
    sound_design: str = ""
    lighting_notes: str = ""
    start_frame_uri: str | None = None
    end_frame_uri: str | None = None
    keyframe_uris: list[str] = Field(default_factory=list)
    transition_in: str = "cut"
    transition_out: str = "cut"
    edit_notes: str = ""
    visual_prompt: str = ""
    continuity_notes: str = ""
    character_ids: list[str] = Field(default_factory=list)
    reference_asset_ids: list[str] = Field(default_factory=list)
    location_id: str | None = None
    prop_ids: list[str] = Field(default_factory=list)

class CharacterCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    canonical_appearance: str = ""
    wardrobe_rules: str = ""
    voice_profile: str = ""
    negative_constraints: str = ""

class ReferenceAssetCreate(BaseModel):
    character_id: str | None = None
    kind: str = "character_image"
    label: str = Field(min_length=1, max_length=240)
    uri: str = Field(min_length=8)
    view_angle: str = "unspecified"
    approved: bool = False
    metadata_json: dict = Field(default_factory=dict)

class LocationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    visual_description: str = ""
    lighting_rules: str = ""
    geography_rules: str = ""

class PropCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    continuity_rules: str = ""

@app.post("/projects/{project_id}/characters", status_code=201)
async def create_character(project_id: str, payload: CharacterCreate):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id): raise HTTPException(404, "Project not found")
        row = Character(id=str(uuid4()), project_id=project_id, **payload.model_dump())
        session.add(row); await session.commit()
        return {"id": row.id, **payload.model_dump()}

@app.get("/projects/{project_id}/characters")
async def list_characters(project_id: str):
    async with SessionLocal() as session:
        rows = (await session.scalars(select(Character).where(Character.project_id == project_id).order_by(Character.name))).all()
        return [{"id": x.id, "name": x.name, "description": x.description, "canonical_appearance": x.canonical_appearance,
                 "wardrobe_rules": x.wardrobe_rules, "voice_profile": x.voice_profile, "negative_constraints": x.negative_constraints} for x in rows]

@app.post("/projects/{project_id}/references", status_code=201)
async def create_reference(project_id: str, payload: ReferenceAssetCreate):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id): raise HTTPException(404, "Project not found")
        if payload.character_id:
            character = await session.get(Character, payload.character_id)
            if not character or character.project_id != project_id: raise HTTPException(404, "Character not found in project")
        row = ReferenceAsset(id=str(uuid4()), project_id=project_id, **payload.model_dump())
        session.add(row); await session.commit()
        return {"id": row.id, **payload.model_dump()}

@app.post("/projects/{project_id}/locations", status_code=201)
async def create_location(project_id: str, payload: LocationCreate):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id): raise HTTPException(404, "Project not found")
        row = Location(id=str(uuid4()), project_id=project_id, **payload.model_dump())
        session.add(row); await session.commit()
        return {"id": row.id, **payload.model_dump()}

@app.post("/projects/{project_id}/props", status_code=201)
async def create_prop(project_id: str, payload: PropCreate):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id): raise HTTPException(404, "Project not found")
        row = Prop(id=str(uuid4()), project_id=project_id, **payload.model_dump())
        session.add(row); await session.commit()
        return {"id": row.id, **payload.model_dump()}

@app.post("/projects/{project_id}/scenes", status_code=201)
async def create_scene(project_id: str, payload: SceneCreate):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        scene = Scene(id=str(uuid4()), project_id=project_id, **payload.model_dump())
        session.add(scene)
        await session.commit()
        return {"id": scene.id, **payload.model_dump()}

@app.get("/projects/{project_id}/scenes")
async def list_scenes(project_id: str):
    async with SessionLocal() as session:
        scenes = (await session.scalars(select(Scene).where(Scene.project_id == project_id).order_by(Scene.number))).all()
        return [{"id": s.id, "number": s.number, "title": s.title, "synopsis": s.synopsis,
                 "location": s.location, "time_of_day": s.time_of_day, "target_seconds": s.target_seconds} for s in scenes]

@app.post("/projects/{project_id}/scenes/{scene_id}/shots", status_code=201)
async def create_shot(project_id: str, scene_id: str, payload: ShotCreate):
    async with SessionLocal() as session:
        scene = await session.get(Scene, scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Scene not found")
        if payload.location_id:
            location = await session.get(Location, payload.location_id)
            if not location or location.project_id != project_id: raise HTTPException(422, "Location does not belong to this project")
        for cid in payload.character_ids:
            row = await session.get(Character, cid)
            if not row or row.project_id != project_id: raise HTTPException(422, "Character does not belong to this project")
        for aid in payload.reference_asset_ids:
            row = await session.get(ReferenceAsset, aid)
            if not row or row.project_id != project_id: raise HTTPException(422, "Reference does not belong to this project")
        for pid in payload.prop_ids:
            row = await session.get(Prop, pid)
            if not row or row.project_id != project_id: raise HTTPException(422, "Prop does not belong to this project")
        shot = Shot(id=str(uuid4()), scene_id=scene_id, **payload.model_dump())
        session.add(shot)
        await session.commit()
        return {"id": shot.id, **payload.model_dump(), "status": shot.status}

@app.get("/projects/{project_id}/shots")
async def list_shots(project_id: str):
    async with SessionLocal() as session:
        scenes = (await session.scalars(select(Scene).where(Scene.project_id == project_id))).all()
        if not scenes:
            return []
        shots = (await session.scalars(select(Shot).where(Shot.scene_id.in_([s.id for s in scenes])).order_by(Shot.scene_id, Shot.number))).all()
        return [{"id": s.id, "scene_id": s.scene_id, "number": s.number, "description": s.description,
                 "duration_seconds": s.duration_seconds, "camera": s.camera, "shot_type": s.shot_type,
                 "framing": s.framing, "camera_angle": s.camera_angle, "camera_movement": s.camera_movement,
                 "lens_mm": s.lens_mm, "aspect_ratio": s.aspect_ratio, "frame_rate": s.frame_rate,
                 "subject_blocking": s.subject_blocking, "action_beats": s.action_beats,
                 "dialogue": s.dialogue, "sound_design": s.sound_design, "lighting_notes": s.lighting_notes,
                 "start_frame_uri": s.start_frame_uri, "end_frame_uri": s.end_frame_uri,
                 "keyframe_uris": s.keyframe_uris, "transition_in": s.transition_in,
                 "transition_out": s.transition_out, "edit_notes": s.edit_notes, "status": s.status,
                 "continuity_notes": s.continuity_notes, "character_ids": s.character_ids,
                 "reference_asset_ids": s.reference_asset_ids, "location_id": s.location_id,
                 "prop_ids": s.prop_ids, "asset_url": s.asset_url,
                 "provider_job_id": s.provider_job_id, "provider_name": s.provider_name,
                 "provider_error": s.provider_error, "generation_approved": s.generation_approved,
                 "estimated_cost_usd": s.estimated_cost_usd} for s in shots]

@app.get("/projects/{project_id}/progress")
async def project_progress(project_id: str):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        tasks = (await session.scalars(select(ProductionTask).where(ProductionTask.project_id == project_id))).all()
        scenes = (await session.scalars(select(Scene).where(Scene.project_id == project_id))).all()
        shots = []
        if scenes:
            shots = (await session.scalars(select(Shot).where(Shot.scene_id.in_([s.id for s in scenes])))).all()
        states = ["blocked", "ready", "running", "review", "completed", "failed"]
        return {"project_id": project_id, "task_counts": {state: sum(t.status == state for t in tasks) for state in states},
                "scene_count": len(scenes), "shot_count": len(shots), "shot_seconds_planned": sum(s.duration_seconds for s in shots)}

@app.post("/projects/{project_id}/start-durable")
async def start_durable_workflow(project_id: str):
    try:
        from temporalio.client import Client
        from creatoros.temporal_workflows import FeatureFilmWorkflow
        async with SessionLocal() as session:
            if not await session.get(Project, project_id):
                raise HTTPException(404, "Project not found")
        client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
        handle = await client.start_workflow(
            FeatureFilmWorkflow.run, project_id,
            id="creatoros-film-" + project_id,
            task_queue=settings.temporal_task_queue,
        )
        return {"workflow_id": handle.id, "run_id": handle.result_run_id, "status": "started"}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Temporal is unavailable or workflow already exists: " + str(exc)[:180])

@app.post("/projects/{project_id}/durable-approve/{task_id}")
async def durable_approve(project_id: str, task_id: str):
    try:
        from temporalio.client import Client
        async with SessionLocal() as session:
            task = await session.get(ProductionTask, task_id)
            if not task or task.project_id != project_id:
                raise HTTPException(404, "Task not found")
            if task.status != "review":
                raise HTTPException(409, "Task is not awaiting review")
        client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
        handle = client.get_workflow_handle("creatoros-film-" + project_id)
        await handle.signal("approve_stage", task_id)
        return {"accepted": True, "task_id": task_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Could not signal durable workflow: " + str(exc)[:180])


@app.post("/projects/{project_id}/shots/{shot_id}/generate")
async def generate_shot(project_id: str, shot_id: str):
    """Submit one paid shot-generation job to the configured fal endpoint."""
    from creatoros.fal_provider import FalQueueProvider, ProviderNotConfigured
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if not shot.generation_approved:
            raise HTTPException(409, "Paid generation requires explicit shot-level approval first")
        if shot.provider_job_id:
            raise HTTPException(409, "This shot already has a provider job; poll it instead of resubmitting")
        characters = []
        if shot.character_ids:
            characters = list((await session.scalars(select(Character).where(Character.id.in_(shot.character_ids), Character.project_id == project_id))).all())
        references = []
        if shot.reference_asset_ids:
            references = list((await session.scalars(select(ReferenceAsset).where(ReferenceAsset.id.in_(shot.reference_asset_ids), ReferenceAsset.project_id == project_id))).all())
        location = await session.get(Location, shot.location_id) if shot.location_id else None
        props = []
        if shot.prop_ids:
            props = list((await session.scalars(select(Prop).where(Prop.id.in_(shot.prop_ids), Prop.project_id == project_id))).all())
        character_context = "\\n".join(
            f"Character {c.name}: {c.canonical_appearance}. Wardrobe: {c.wardrobe_rules}. Avoid: {c.negative_constraints}"
            for c in characters
        )
        reference_context = "\\n".join(f"Approved visual reference ({a.view_angle}): {a.uri}" for a in references if a.approved)
        world_context = ""
        if location:
            world_context = f"Location {location.name}: {location.visual_description}. Lighting: {location.lighting_rules}. Geography: {location.geography_rules}"
        prop_context = "\\n".join(f"Prop {p.name}: {p.description}. Continuity: {p.continuity_rules}" for p in props)
        prompt = "\n".join(part for part in [
            shot.visual_prompt or shot.description,
            ("Camera: " + shot.camera) if shot.camera else "",
            ("Continuity: " + shot.continuity_notes) if shot.continuity_notes else "",
            ("Scene: " + scene.title + ". " + scene.synopsis) if scene.synopsis else "",
            "Shot type: " + shot.shot_type,
            ("Framing: " + shot.framing) if shot.framing else "",
            ("Camera angle: " + shot.camera_angle) if shot.camera_angle else "",
            ("Camera movement: " + shot.camera_movement) if shot.camera_movement else "",
            ("Lens: " + str(shot.lens_mm) + "mm") if shot.lens_mm else "",
            ("Aspect ratio: " + shot.aspect_ratio + "; frame rate: " + str(shot.frame_rate)) if shot.aspect_ratio else "",
            ("Blocking: " + shot.subject_blocking) if shot.subject_blocking else "",
            ("Action beats: " + str(shot.action_beats)) if shot.action_beats else "",
            ("Dialogue: " + shot.dialogue) if shot.dialogue else "",
            ("Sound design: " + shot.sound_design) if shot.sound_design else "",
            ("Lighting: " + shot.lighting_notes) if shot.lighting_notes else "",
            ("Start frame reference: " + shot.start_frame_uri) if shot.start_frame_uri else "",
            ("End frame reference: " + shot.end_frame_uri) if shot.end_frame_uri else "",
            ("Keyframe references: " + ", ".join(shot.keyframe_uris)) if shot.keyframe_uris else "",
            character_context, reference_context, world_context, prop_context,
        ] if part)
        # Provider credentials belong to the CreatorOS server, never to the
        # signed-in user. Prefer the configured fal queue endpoint; use Luma
        # automatically when fal is not configured and the shot fits Ray 3.2.
        from creatoros.media_provider_selection import select_video_provider
        selection = select_video_provider(
            fal_key=settings.fal_key,
            fal_video_endpoint=settings.fal_video_endpoint,
            minimax_api_key=settings.minimax_api_key,
            luma_api_key=settings.luma_api_key,
            duration_seconds=shot.duration_seconds,
        )
        try:
            if selection and selection.name == "fal":
                provider = FalQueueProvider()
                job = await provider.submit({"prompt": prompt, "duration": shot.duration_seconds})
                shot.provider_job_id = job["request_id"]
                shot.provider_status_url = job["status_url"]
                shot.provider_response_url = job["response_url"]
                shot.provider_name = "fal"
                provider_name = "fal"
            elif selection and selection.name == "minimax_h3":
                from creatoros.minimax_provider import MiniMaxH3Provider, build_h3_payload
                # First-frame and multi-reference modes are mutually exclusive in H3.
                first_frame = shot.start_frame_uri if (shot.start_frame_uri or "").startswith("https://") else None
                h3_references = [] if first_frame else [
                    asset.uri for asset in references
                    if asset.approved and (asset.uri or "").startswith("https://")
                ][:9]
                h3_payload = build_h3_payload(
                    prompt=prompt, model="MiniMax-H3" if first_frame else "MiniMax-H3-Lite", resolution="768P",
                    duration=shot.duration_seconds, ratio=shot.aspect_ratio or "16:9",
                    generate_audio=True, first_frame_image=first_frame,
                    reference_images=h3_references,
                )
                job = await MiniMaxH3Provider().submit(h3_payload)
                shot.provider_job_id = job["provider_task_id"]
                shot.provider_status_url = job["status_url"]
                shot.provider_response_url = ""
                shot.provider_name = "minimax_h3"
                provider_name = "minimax_h3"
            elif selection and selection.name == "minimax_hailuo_2_3":
                from creatoros.minimax_provider import MiniMaxHailuoProvider
                payload = MiniMaxHailuoProvider.build_payload(
                    prompt=prompt, duration_seconds=shot.duration_seconds,
                    resolution="768P", first_frame_image=shot.start_frame_uri or None,
                )
                job = await MiniMaxHailuoProvider().submit(payload)
                shot.provider_job_id = job["request_id"]
                shot.provider_status_url = job["status_url"]
                shot.provider_response_url = ""
                shot.provider_name = "minimax_hailuo_2_3"
                provider_name = "minimax_hailuo_2_3"
            elif selection and selection.name == "luma_ray_3_2":
                from creatoros.luma_provider import LumaRay32Provider, build_ray32_payload
                if shot.duration_seconds not in (5, 10):
                    raise HTTPException(422, "No configured provider supports this shot duration; choose 5 or 10 seconds for the available Luma fallback")
                luma_payload = build_ray32_payload(
                    prompt=prompt, duration_seconds=shot.duration_seconds,
                    aspect_ratio=shot.aspect_ratio,
                    start_frame_uri=shot.start_frame_uri,
                    end_frame_uri=shot.end_frame_uri,
                    keyframe_uris=shot.keyframe_uris,
                    keyframe_indexes=shot.keyframe_indexes,
                )
                job = await LumaRay32Provider().submit(luma_payload)
                shot.provider_job_id = job["request_id"]
                shot.provider_status_url = job["status_url"]
                shot.provider_response_url = job["status_url"]
                shot.provider_name = "luma_ray_3_2"
                provider_name = "luma_ray_3_2"
            else:
                raise HTTPException(
                    503,
                    "Video generation is not configured on CreatorOS yet. The platform administrator must connect a server-side video provider; users do not need to enter API keys.",
                )
        except HTTPException:
            raise
        except ProviderNotConfigured as exc:
            raise HTTPException(503, str(exc))
        except Exception as exc:
            from creatoros.minimax_provider import MiniMaxNotConfigured
            if isinstance(exc, MiniMaxNotConfigured):
                raise HTTPException(503, str(exc))
            if isinstance(exc, ValueError):
                raise HTTPException(422, str(exc))
            raise HTTPException(502, "Provider submission failed: " + str(exc)[:200])
        shot.status = "queued"
        await session.commit()
        return {"shot_id": shot.id, "provider": provider_name,
                "request_id": shot.provider_job_id, "status": "queued"}

@app.get("/projects/{project_id}/shots/{shot_id}/generation")
async def get_shot_generation(project_id: str, shot_id: str):
    """Poll an existing asynchronous provider job without submitting a duplicate."""
    from creatoros.fal_provider import FalQueueProvider, ProviderNotConfigured
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if not shot.provider_status_url:
            raise HTTPException(409, "No provider job has been submitted for this shot")
        try:
            result = None
            if shot.provider_name == "minimax_h3":
                from creatoros.minimax_provider import MiniMaxH3Provider
                status = await MiniMaxH3Provider().status(shot.provider_job_id)
                state = str(status.get("status", "")).lower()
                if state == "succeeded" and status.get("media_url"):
                    shot.asset_url = status["media_url"]
                    shot.status = "review"
                elif state == "failed":
                    shot.status = "failed"
                    shot.provider_error = str(status.get("failure_message") or status.get("failure_code") or "MiniMax H3 generation failed")[:2000]
                else:
                    shot.status = "processing" if state == "running" else "queued"
            elif shot.provider_name == "minimax_hailuo_2_3":
                from creatoros.minimax_provider import MiniMaxHailuoProvider
                status = await MiniMaxHailuoProvider().status(shot.provider_job_id)
                state = str(status.get("status", "")).lower()
                if state == "success" and status.get("download_url"):
                    shot.asset_url = status["download_url"]
                    shot.status = "review"
                elif state in {"fail", "failed"}:
                    shot.status = "failed"
                    shot.provider_error = str((status.get("base_resp") or {}).get("status_msg") or "MiniMax generation failed")[:2000]
                else:
                    shot.status = "processing" if state == "processing" else "queued"
            elif shot.provider_name == "luma_ray_3_2":
                from creatoros.luma_provider import LumaRay32Provider
                status = await LumaRay32Provider().status(shot.provider_job_id)
                state = str(status.get("state", "unknown")).lower()
                if state == "completed":
                    outputs = status.get("output") or []
                    video_url = next((item.get("url") for item in outputs if item.get("type") == "video" and item.get("url")), None)
                    if video_url:
                        shot.asset_url = video_url
                        shot.status = "review"
                    else:
                        shot.status = "failed"
                        shot.provider_error = "Luma completed without a video URL"
                elif state == "failed":
                    shot.status = "failed"
                    shot.provider_error = str(status.get("failure_reason") or status.get("failure_code") or "Luma generation failed")[:2000]
                else:
                    shot.status = "processing" if state in {"dreaming", "processing", "rendering"} else "queued"
            else:
                provider = FalQueueProvider()
                status = await provider.status(shot.provider_status_url)
                state = str(status.get("status", "unknown")).lower()
                if state == "completed" and shot.provider_response_url:
                    result = await provider.result(shot.provider_response_url)
                    shot.status = "review"
                elif state in {"failed", "error"}:
                    shot.status = "failed"
                    shot.provider_error = str(status.get("error", "Provider job failed"))[:2000]
                else:
                    shot.status = "processing" if state in {"in_progress", "running"} else "queued"
            await session.commit()
            return {"shot_id": shot.id, "provider": shot.provider_name,
                    "status": shot.status, "provider_status": status, "result": result,
                    "asset_url": shot.asset_url}
        except ProviderNotConfigured as exc:
            raise HTTPException(503, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Provider polling failed: " + str(exc)[:200])


class GenerationApproval(BaseModel):
    estimated_cost_usd: float = Field(gt=0, le=10000)

@app.post("/projects/{project_id}/shots/{shot_id}/approve-generation")
async def approve_shot_generation(project_id: str, shot_id: str, payload: GenerationApproval):
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if shot.provider_job_id:
            raise HTTPException(409, "A provider job already exists for this shot")
        shot.estimated_cost_usd = payload.estimated_cost_usd
        shot.generation_approved = True
        await session.commit()
        return {"shot_id": shot.id, "generation_approved": True,
                "estimated_cost_usd": shot.estimated_cost_usd}

@app.get("/projects/{project_id}/continuity-report")
async def continuity_report(project_id: str):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        characters = list((await session.scalars(select(Character).where(Character.project_id == project_id))).all())
        scenes = list((await session.scalars(select(Scene).where(Scene.project_id == project_id))).all())
        shots = []
        if scenes:
            shots = list((await session.scalars(select(Shot).where(Shot.scene_id.in_([s.id for s in scenes])))).all())
        approved = list((await session.scalars(select(ReferenceAsset).where(
            ReferenceAsset.project_id == project_id, ReferenceAsset.approved.is_(True)))).all())
        by_character = {}
        for asset in approved:
            if asset.character_id:
                by_character.setdefault(asset.character_id, []).append(asset.id)
        known_characters = {c.id for c in characters}
        issues = []
        for shot in shots:
            for cid in shot.character_ids or []:
                if cid not in known_characters:
                    issues.append({"shot_id": shot.id, "type": "unknown_character", "severity": "error"})
                elif cid not in by_character:
                    issues.append({"shot_id": shot.id, "type": "missing_approved_character_reference", "character_id": cid, "severity": "warning"})
            if shot.character_ids and not (shot.continuity_notes or "").strip():
                issues.append({"shot_id": shot.id, "type": "missing_continuity_notes", "severity": "warning"})
            selected_refs = set(shot.reference_asset_ids or [])
            if selected_refs and not selected_refs.issubset({a.id for a in approved}):
                issues.append({"shot_id": shot.id, "type": "unapproved_reference_selected", "severity": "warning"})
        return {"project_id": project_id, "characters": len(characters), "shots": len(shots),
                "approved_references": len(approved), "issue_count": len(issues),
                "ready_for_generation": not any(i["severity"] == "error" for i in issues),
                "issues": issues,
                "limitation": "Metadata validation only; no computer-vision identity comparison is performed."}


@app.post("/projects/{project_id}/wake")
async def wake_durable_workflow(project_id: str):
    """Wake a live durable workflow after external work has made progress."""
    try:
        from temporalio.client import Client
        async with SessionLocal() as session:
            if not await session.get(Project, project_id):
                raise HTTPException(404, "Project not found")
        client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
        handle = client.get_workflow_handle("creatoros-film-" + project_id)
        await handle.signal("wake")
        return {"accepted": True, "workflow_id": handle.id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Could not wake workflow: " + str(exc)[:180])


@app.get("/projects/{project_id}/storyboard")
async def storyboard_report(project_id: str):
    """Return an ordered, production-facing storyboard and shot-list validation."""
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        scenes = list((await session.scalars(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.number)
        )).all())
        result, issues = [], []
        total_seconds = 0
        for scene in scenes:
            shots = list((await session.scalars(
                select(Shot).where(Shot.scene_id == scene.id).order_by(Shot.number)
            )).all())
            scene_seconds = sum(s.duration_seconds for s in shots)
            total_seconds += scene_seconds
            if not shots:
                issues.append({"scene_id": scene.id, "type": "scene_has_no_shots", "severity": "error"})
            if scene.target_seconds and abs(scene_seconds - scene.target_seconds) > max(10, scene.target_seconds * 0.2):
                issues.append({"scene_id": scene.id, "type": "scene_duration_outside_tolerance",
                               "planned_seconds": scene_seconds, "target_seconds": scene.target_seconds, "severity": "warning"})
            for shot in shots:
                if not shot.framing:
                    issues.append({"shot_id": shot.id, "type": "missing_framing", "severity": "warning"})
                if not shot.camera_movement:
                    issues.append({"shot_id": shot.id, "type": "missing_camera_movement", "severity": "warning"})
                if not shot.subject_blocking:
                    issues.append({"shot_id": shot.id, "type": "missing_subject_blocking", "severity": "warning"})
                if shot.duration_seconds > 10 and not shot.action_beats:
                    issues.append({"shot_id": shot.id, "type": "long_shot_without_action_beats", "severity": "warning"})
            result.append({
                "scene_id": scene.id, "number": scene.number, "title": scene.title,
                "synopsis": scene.synopsis, "target_seconds": scene.target_seconds,
                "planned_seconds": scene_seconds,
                "shots": [{
                    "id": s.id, "number": s.number, "description": s.description,
                    "duration_seconds": s.duration_seconds, "shot_type": s.shot_type,
                    "framing": s.framing, "camera_angle": s.camera_angle,
                    "camera_movement": s.camera_movement, "lens_mm": s.lens_mm,
                    "subject_blocking": s.subject_blocking, "action_beats": s.action_beats,
                    "dialogue": s.dialogue, "sound_design": s.sound_design,
                    "lighting_notes": s.lighting_notes, "start_frame_uri": s.start_frame_uri,
                    "end_frame_uri": s.end_frame_uri, "keyframe_uris": s.keyframe_uris,
                    "transition_in": s.transition_in, "transition_out": s.transition_out,
                    "edit_notes": s.edit_notes, "status": s.status, "asset_url": s.asset_url
                } for s in shots]
            })
        return {"project_id": project_id, "title": project.title, "scene_count": len(scenes),
                "shot_count": sum(len(s["shots"]) for s in result), "planned_seconds": total_seconds,
                "planned_minutes": round(total_seconds / 60, 2), "scenes": result,
                "issues": issues, "ready_for_storyboard_review": not any(x["severity"] == "error" for x in issues)}


@app.post("/projects/{project_id}/shots/{shot_id}/generate-luma")
async def generate_shot_luma(project_id: str, shot_id: str):
    """Submit an explicitly approved shot to Luma Ray 3.2."""
    from creatoros.luma_provider import LumaRay32Provider, LumaNotConfigured, build_ray32_payload
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if not shot.generation_approved:
            raise HTTPException(409, "Paid generation requires explicit shot-level approval first")
        if shot.provider_job_id:
            raise HTTPException(409, "This shot already has a provider job")
        if shot.duration_seconds not in (5, 10):
            raise HTTPException(422, "Luma Ray 3.2 adapter accepts 5 or 10 second shots only")
        prompt = "\\n".join(part for part in [
            shot.visual_prompt or shot.description,
            ("Camera: " + shot.camera) if shot.camera else "",
            ("Framing: " + shot.framing) if shot.framing else "",
            ("Movement: " + shot.camera_movement) if shot.camera_movement else "",
            ("Blocking: " + shot.subject_blocking) if shot.subject_blocking else "",
            ("Action beats: " + str(shot.action_beats)) if shot.action_beats else "",
            ("Dialogue: " + shot.dialogue) if shot.dialogue else "",
            ("Lighting: " + shot.lighting_notes) if shot.lighting_notes else "",
            ("Continuity: " + shot.continuity_notes) if shot.continuity_notes else "",
        ] if part)
        try:
            payload = build_ray32_payload(
                prompt=prompt, duration_seconds=shot.duration_seconds,
                aspect_ratio=shot.aspect_ratio,
                start_frame_uri=shot.start_frame_uri,
                end_frame_uri=shot.end_frame_uri,
                keyframe_uris=shot.keyframe_uris,
                keyframe_indexes=shot.keyframe_indexes,
            )
            provider = LumaRay32Provider()
            job = await provider.submit(payload)
        except LumaNotConfigured as exc:
            raise HTTPException(503, str(exc))
        except ValueError as exc:
            raise HTTPException(422, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Luma submission failed: " + str(exc)[:200])
        shot.provider_job_id = job["request_id"]
        shot.provider_status_url = job["status_url"]
        shot.provider_response_url = job["status_url"]
        shot.provider_name = "luma_ray_3_2"
        shot.status = "queued"
        await session.commit()
        return {"shot_id": shot.id, "provider": "luma_ray_3_2",
                "generation_id": shot.provider_job_id, "status": "queued"}

@app.get("/projects/{project_id}/shots/{shot_id}/generation-luma")
async def poll_shot_luma(project_id: str, shot_id: str):
    """Poll Luma generation; completed output URLs are temporary presigned links."""
    from creatoros.luma_provider import LumaRay32Provider, LumaNotConfigured
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if shot.provider_name != "luma_ray_3_2" or not shot.provider_job_id:
            raise HTTPException(409, "No Luma generation exists for this shot")
        try:
            data = await LumaRay32Provider().status(shot.provider_job_id)
            state = str(data.get("state", "unknown")).lower()
            if state == "completed":
                outputs = data.get("output") or []
                video = next((item.get("url") for item in outputs if item.get("type") == "video" and item.get("url")), None)
                if video:
                    shot.asset_url = video
                    shot.status = "review"
                else:
                    shot.status = "failed"
                    shot.provider_error = "Luma completed without a video URL"
            elif state == "failed":
                shot.status = "failed"
                shot.provider_error = str(data.get("failure_reason") or data.get("failure_code") or "Luma generation failed")[:2000]
            else:
                shot.status = "processing" if state in {"dreaming", "processing", "rendering"} else "queued"
            await session.commit()
            return {"shot_id": shot.id, "status": shot.status, "provider_state": state,
                    "asset_url": shot.asset_url,
                    "url_expiry_note": "Luma output URLs are presigned and expire after about one hour; copy the asset to durable storage promptly." if shot.asset_url else None,
                    "failure_reason": data.get("failure_reason")}
        except LumaNotConfigured as exc:
            raise HTTPException(503, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Luma polling failed: " + str(exc)[:200])

@app.get("/projects/{project_id}/timeline.otio")
async def export_project_timeline_otio(project_id: str):
    """Export an OTIO-compatible picture cut list with source media references."""
    from fastapi.responses import Response
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        scenes = list((await session.scalars(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.number)
        )).all())
        clips = []
        for scene in scenes:
            shots = list((await session.scalars(
                select(Shot).where(Shot.scene_id == scene.id).order_by(Shot.number)
            )).all())
            for shot in shots:
                rate = shot.frame_rate or 24
                duration = shot.duration_seconds * rate
                media_ref = ({"OTIO_SCHEMA": "ExternalReference.1", "target_url": shot.asset_url,
                              "available_range": {"OTIO_SCHEMA": "TimeRange.1",
                                  "start_time": {"OTIO_SCHEMA": "RationalTime.1", "value": 0, "rate": rate},
                                  "duration": {"OTIO_SCHEMA": "RationalTime.1", "value": duration, "rate": rate}},
                              "metadata": {}}
                             if shot.asset_url else
                             {"OTIO_SCHEMA": "MissingReference.1", "name": "Pending: " + shot.description,
                              "available_range": None, "metadata": {}})
                clips.append({
                    "OTIO_SCHEMA": "Clip.2", "name": f"SC{scene.number:03d}_SH{shot.number:03d}_{shot.description[:60]}",
                    "media_reference": media_ref,
                    "source_range": {"OTIO_SCHEMA": "TimeRange.1",
                        "start_time": {"OTIO_SCHEMA": "RationalTime.1", "value": 0, "rate": rate},
                        "duration": {"OTIO_SCHEMA": "RationalTime.1", "value": duration, "rate": rate}},
                    "effects": [], "markers": [],
                    "metadata": {"creatoros": {"scene_id": scene.id, "shot_id": shot.id,
                        "status": shot.status, "transition_in_intent": shot.transition_in,
                        "transition_out_intent": shot.transition_out, "dialogue": shot.dialogue,
                        "sound_design": shot.sound_design, "edit_notes": shot.edit_notes}}
                })
        timeline = {"OTIO_SCHEMA": "Timeline.1", "name": project.title,
            "global_start_time": None, "metadata": {"creatoros": {"project_id": project_id}},
            "tracks": {"OTIO_SCHEMA": "Stack.1", "name": "Tracks", "children": [
                {"OTIO_SCHEMA": "Track.1", "name": "Picture", "kind": "Video",
                 "children": clips, "source_range": None, "effects": [], "markers": [], "metadata": {}}
            ], "source_range": None, "effects": [], "markers": [], "metadata": {}}}
        return Response(content=__import__("json").dumps(timeline, ensure_ascii=False, indent=2),
                        media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="{project_id}.otio"'})


@app.post("/projects/{project_id}/shots/{shot_id}/archive-luma")
async def archive_luma_shot(project_id: str, shot_id: str):
    """Refresh the Luma result URL, download it safely, probe it, and archive locally."""
    from pathlib import Path
    from creatoros.luma_provider import LumaRay32Provider, LumaNotConfigured
    from creatoros.media_pipeline import download_luma_video, probe_video, MediaIngestError
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if shot.provider_name != "luma_ray_3_2" or not shot.provider_job_id:
            raise HTTPException(409, "No Luma generation exists for this shot")
        try:
            data = await LumaRay32Provider().status(shot.provider_job_id)
            if str(data.get("state", "")).lower() != "completed":
                raise HTTPException(409, "Luma generation is not completed yet")
            outputs = data.get("output") or []
            url = next((item.get("url") for item in outputs if item.get("type") == "video" and item.get("url")), None)
            if not url:
                raise HTTPException(502, "Completed Luma generation has no video output")
            root = Path(settings.media_storage_dir).resolve()
            destination = root / project_id / (shot_id + ".mp4")
            try:
                info = await download_luma_video(url, destination, settings.media_max_bytes)
                probe = await probe_video(destination, settings.ffprobe_binary)
            except MediaIngestError as exc:
                raise HTTPException(502, str(exc))
            shot.asset_url = destination.as_uri()
            shot.status = "review"
            shot.provider_error = None
            await session.commit()
            return {"shot_id": shot.id, "status": shot.status, "asset_url": shot.asset_url,
                    "archive": info, "probe": probe,
                    "note": "Media archived on this server's local disk. Back up the media directory; this is not cloud replication."}
        except HTTPException:
            raise
        except LumaNotConfigured as exc:
            raise HTTPException(503, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Luma archive failed: " + str(exc)[:200])


@app.post("/projects/{project_id}/shots/{shot_id}/archive-minimax")
async def archive_minimax_shot(project_id: str, shot_id: str):
    """Refresh, safely download, probe and archive a completed MiniMax video."""
    from pathlib import Path
    from creatoros.minimax_provider import MiniMaxHailuoProvider, MiniMaxNotConfigured
    from creatoros.media_pipeline import download_luma_video, probe_video, MediaIngestError
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if shot.provider_name != "minimax_hailuo_2_3" or not shot.provider_job_id:
            raise HTTPException(409, "No MiniMax Hailuo generation exists for this shot")
        try:
            data = await MiniMaxHailuoProvider().status(shot.provider_job_id)
            if str(data.get("status", "")).lower() != "success":
                raise HTTPException(409, "MiniMax generation is not completed yet")
            url = data.get("download_url")
            if not url:
                raise HTTPException(502, "Completed MiniMax generation has no downloadable video")
            root = Path(settings.media_storage_dir).resolve()
            destination = root / project_id / (shot_id + ".mp4")
            try:
                info = await download_luma_video(url, destination, settings.media_max_bytes)
                probe = await probe_video(destination, settings.ffprobe_binary)
            except MediaIngestError as exc:
                raise HTTPException(502, str(exc))
            shot.asset_url = destination.as_uri()
            shot.status = "review"
            shot.provider_error = None
            await session.commit()
            return {"shot_id": shot.id, "status": shot.status, "asset_url": shot.asset_url,
                    "archive": info, "probe": probe,
                    "note": "Media archived on this server's local disk. Back up the media directory; this is not cloud replication."}
        except HTTPException:
            raise
        except MiniMaxNotConfigured as exc:
            raise HTTPException(503, str(exc))
        except Exception as exc:
            raise HTTPException(502, "MiniMax archive failed: " + str(exc)[:200])


@app.get("/projects/{project_id}/shots/{shot_id}/media")
async def get_archived_shot_media(project_id: str, shot_id: str):
    """Serve only an already-archived shot file contained in the configured media root."""
    from pathlib import Path
    from creatoros.media_pipeline import local_media_path, MediaIngestError
    async with SessionLocal() as session:
        shot = await session.get(Shot, shot_id)
        if not shot:
            raise HTTPException(404, "Shot not found")
        scene = await session.get(Scene, shot.scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if not shot.asset_url:
            raise HTTPException(409, "This shot has no archived media yet")
        try:
            path = local_media_path(shot.asset_url, Path(settings.media_storage_dir))
        except MediaIngestError as exc:
            raise HTTPException(409, "Archive this Luma result before previewing it") from exc
        return FileResponse(path, media_type="video/mp4", filename=f"creatoros-shot-{shot.number}.mp4")


@app.post("/projects/{project_id}/assemble-picture-cut")
async def assemble_project_picture_cut(project_id: str):
    """Build a normalized, silent H.264 review cut from all archived project shots."""
    from pathlib import Path
    from creatoros.media_pipeline import (
        assemble_picture_cut, local_media_path, probe_video, MediaIngestError
    )
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        scenes = list((await session.scalars(
            select(Scene).where(Scene.project_id == project_id).order_by(Scene.number)
        )).all())
        if not scenes:
            raise HTTPException(409, "Project has no scenes")
        shots = []
        for scene in scenes:
            scene_shots = list((await session.scalars(
                select(Shot).where(Shot.scene_id == scene.id).order_by(Shot.number)
            )).all())
            shots.extend(scene_shots)
        if not shots:
            raise HTTPException(409, "Project has no shots")
        if any(not shot.asset_url for shot in shots):
            missing = [shot.id for shot in shots if not shot.asset_url]
            raise HTTPException(409, detail={"message": "Every shot must have archived media before assembly",
                                             "missing_shot_ids": missing[:50], "missing_count": len(missing)})
        root = Path(settings.media_storage_dir).resolve()
        try:
            input_paths = [local_media_path(shot.asset_url, root) for shot in shots]
            for path in input_paths:
                await probe_video(path, settings.ffprobe_binary)
            output_dir = (root / project_id).resolve()
            if not output_dir.is_relative_to(root):
                raise MediaIngestError("Invalid project media directory")
            output_path = output_dir / "review-cut.mp4"
            result = await assemble_picture_cut(
                input_paths, output_path, settings.ffmpeg_binary,
                settings.assembly_timeout_seconds
            )
            probe = await probe_video(output_path, settings.ffprobe_binary)
            return {"project_id": project_id, "status": "review_cut_created",
                    "clip_count": len(input_paths), "output_path": str(output_path),
                    "size_bytes": result["size_bytes"], "sha256": result["sha256"],
                    "probe": probe,
                    "limitations": ["Picture-only cut: audio is not mixed.",
                                    "Shot transitions are not rendered; clips are hard-cut.",
                                    "No visual continuity or editorial quality scoring is performed."]}
        except MediaIngestError as exc:
            raise HTTPException(422, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Picture assembly failed: " + str(exc)[:300])


@app.get("/projects/{project_id}/review-cut")
async def download_project_review_cut(project_id: str):
    """Serve the assembled project MP4 from the project's own media directory."""
    from pathlib import Path
    from creatoros.media_pipeline import MediaIngestError
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        root = Path(settings.media_storage_dir).resolve()
        project_dir = (root / project_id).resolve()
        if not project_dir.is_relative_to(root):
            raise HTTPException(400, "Invalid project media directory")
        path = project_dir / "review-cut.mp4"
        if not path.is_file():
            raise HTTPException(409, "Create the picture review cut first")
        return FileResponse(path, media_type="video/mp4", filename=f"creatoros-{project_id}-review-cut.mp4")


class AudioTrackInput(BaseModel):
    file: str = Field(min_length=1, max_length=500)
    offset_ms: int = Field(default=0, ge=0, le=86400000)
    gain: float = Field(default=1.0, ge=0, le=4)
    role: str = Field(default="dialogue", pattern="^(dialogue|music|effects|ambience|voiceover)$")

class SubtitleCueInput(BaseModel):
    start_ms: int = Field(ge=0, le=86400000)
    end_ms: int = Field(gt=0, le=86400000)
    text: str = Field(min_length=1, max_length=1000)

class FinishFilmRequest(BaseModel):
    audio_tracks: list[AudioTrackInput] = Field(min_length=1, max_length=32)
    subtitles: list[SubtitleCueInput] = Field(default_factory=list, max_length=5000)

@app.post("/projects/{project_id}/finish-film")
async def finish_project_film(project_id: str, payload: FinishFilmRequest):
    """Mix supplied audio assets with the picture cut and optionally embed timed subtitles."""
    from pathlib import Path
    from creatoros.media_pipeline import finish_video_with_audio, write_srt, probe_video, MediaIngestError
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        root = Path(settings.media_storage_dir).resolve()
        project_dir = (root / project_id).resolve()
        if not project_dir.is_relative_to(root):
            raise HTTPException(400, "Invalid project media directory")
        picture = project_dir / "review-cut.mp4"
        if not picture.is_file():
            raise HTTPException(409, "Create the picture review cut first")
        try:
            audio_paths = []
            for track in payload.audio_tracks:
                candidate = (project_dir / track.file).resolve()
                if not candidate.is_relative_to(project_dir) or not candidate.is_file():
                    raise MediaIngestError("Audio file is missing or outside this project's media directory")
                audio_paths.append(candidate)
            subtitles_path = None
            if payload.subtitles:
                subtitles_path = write_srt([cue.model_dump() for cue in payload.subtitles],
                                           project_dir / "subtitles.srt")
            output = project_dir / "final-review.mp4"
            result = await finish_video_with_audio(
                picture, audio_paths,
                [track.offset_ms for track in payload.audio_tracks],
                [track.gain for track in payload.audio_tracks],
                output, subtitles_path, settings.ffmpeg_binary,
                settings.assembly_timeout_seconds)
            probe = await probe_video(output, settings.ffprobe_binary)
            return {"project_id": project_id, "status": "final_review_created",
                    "output_path": str(output), "size_bytes": result["size_bytes"],
                    "sha256": result["sha256"], "audio_track_count": result["audio_track_count"],
                    "audio_roles": [track.role for track in payload.audio_tracks],
                    "subtitles_embedded": result["subtitles_embedded"], "probe": probe,
                    "limitations": ["Audio assets must already exist in the project media directory.",
                                    "Voice generation and transcription are not performed here.",
                                    "Subtitle timings are supplied by the caller, not auto-aligned."]}
        except MediaIngestError as exc:
            raise HTTPException(422, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Final film finishing failed: " + str(exc)[:300])


class DialogueLineInput(BaseModel):
    character_id: str = Field(min_length=1, max_length=36)
    voice_id: str = Field(min_length=5, max_length=80)
    text: str = Field(min_length=1, max_length=5000)
    seed: int | None = Field(default=None, ge=0, le=4294967295)
    language_code: str | None = Field(default=None, min_length=2, max_length=2)

class GenerateDialogueRequest(BaseModel):
    approve_paid_generation: bool = False
    lines: list[DialogueLineInput] = Field(min_length=1, max_length=40)

@app.post("/projects/{project_id}/generate-dialogue")
async def generate_project_dialogue(project_id: str, payload: GenerateDialogueRequest):
    """Generate per-character voice clips and character-level timing for a dialogue batch."""
    if not payload.approve_paid_generation:
        raise HTTPException(409, "Set approve_paid_generation=true to authorize paid speech generation.")
    from pathlib import Path
    import json
    from creatoros.audio_provider import ElevenLabsProvider, SpeechProviderError
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        characters = {}
        for character_id in {line.character_id for line in payload.lines}:
            character = await session.get(Character, character_id)
            if not character or character.project_id != project_id:
                raise HTTPException(422, f"Character {character_id} does not belong to this project")
            characters[character_id] = character
        root = Path(settings.media_storage_dir).resolve()
        project_dir = (root / project_id).resolve()
        if not project_dir.is_relative_to(root):
            raise HTTPException(400, "Invalid project media directory")
        dialogue_dir = project_dir / "dialogue"
        outputs, cursor_ms = [], 0
        try:
            provider = ElevenLabsProvider()
            for index, line in enumerate(payload.lines):
                previous = payload.lines[index - 1].text if index else None
                following = payload.lines[index + 1].text if index + 1 < len(payload.lines) else None
                filename = f"line-{index + 1:03d}-{line.character_id}.mp3"
                result = await provider.synthesize_with_timestamps(
                    line.text, line.voice_id, dialogue_dir / filename,
                    model_id=settings.elevenlabs_model_id, seed=line.seed,
                    previous_text=previous, next_text=following,
                    language_code=line.language_code)
                result.update({"character_id": line.character_id,
                    "character_name": characters[line.character_id].name,
                    "voice_id": line.voice_id, "text": line.text, "sequence": index + 1,
                    "start_offset_ms": cursor_ms})
                result["end_offset_ms"] = cursor_ms + int(result["duration_seconds"] * 1000)
                cursor_ms = result["end_offset_ms"]
                outputs.append(result)
            manifest = {"project_id": project_id, "provider": "elevenlabs",
                "model_id": settings.elevenlabs_model_id, "lines": outputs,
                "total_dialogue_duration_ms": cursor_ms}
            manifest_path = dialogue_dir / "dialogue-manifest.json"
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
            return {"status": "dialogue_generated", "line_count": len(outputs),
                "total_dialogue_duration_ms": cursor_ms, "manifest_path": str(manifest_path),
                "lines": [{k: v for k, v in item.items() if k != "alignment"} for item in outputs]}
        except SpeechProviderError as exc:
            raise HTTPException(502, str(exc))
        except Exception as exc:
            raise HTTPException(502, "Dialogue generation failed: " + str(exc)[:300])


class LipSyncRequest(BaseModel):
    video_url: str = Field(min_length=12, max_length=2048)
    audio_url: str = Field(min_length=12, max_length=2048)
    model: str = Field(default="sync-3", pattern="^(sync-3|lipsync-2|lipsync-2-pro|lipsync-1.9.0-beta|react-1)$")
    approve_paid_generation: bool = False
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)

def _validate_provider_media_url(value: str) -> str:
    from urllib.parse import urlsplit
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(422, "Media inputs must be public HTTPS URLs without embedded credentials")
    if parsed.port not in (None, 443):
        raise HTTPException(422, "Media URL must use the standard HTTPS port")
    return value

@app.post("/projects/{project_id}/shots/{shot_id}/lipsync")
async def submit_shot_lipsync(project_id: str, shot_id: str, payload: LipSyncRequest):
    """Submit an explicitly approved shot and audio track to Sync Labs."""
    if not payload.approve_paid_generation:
        raise HTTPException(409, "Set approve_paid_generation=true to authorize paid lip-sync generation.")
    from creatoros.sync_provider import SyncLabsProvider, LipSyncProviderError
    _validate_provider_media_url(payload.video_url)
    _validate_provider_media_url(payload.audio_url)
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = await session.get(Shot, shot_id)
        scene = await session.get(Scene, shot.scene_id) if shot else None
        if not shot or not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if not shot.generation_approved:
            raise HTTPException(409, "Approve this shot before paid lip-sync generation")
        try:
            result = await SyncLabsProvider().create(
                payload.video_url, payload.audio_url, payload.model,
                payload.idempotency_key or f"creatoros-{uuid4()}")
            return {"project_id": project_id, "shot_id": shot_id,
                    "provider": "sync-labs", **result}
        except LipSyncProviderError as exc:
            raise HTTPException(502, str(exc))

@app.get("/projects/{project_id}/shots/{shot_id}/lipsync/{generation_id}")
async def get_shot_lipsync(project_id: str, shot_id: str, generation_id: str):
    from creatoros.sync_provider import SyncLabsProvider, LipSyncProviderError
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = await session.get(Shot, shot_id)
        scene = await session.get(Scene, shot.scene_id) if shot else None
        if not shot or not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
    try:
        return {"project_id": project_id, "shot_id": shot_id,
                "provider": "sync-labs", **await SyncLabsProvider().get(generation_id)}
    except LipSyncProviderError as exc:
        raise HTTPException(502, str(exc))


class CharacterPerformanceRequest(BaseModel):
    character_type: str = Field(default="image", pattern="^(image|video)$")
    character_uri: str = Field(min_length=13, max_length=5242880)
    reference_video_uri: str = Field(min_length=13, max_length=5242880)
    ratio: str = Field(default="1280:720", pattern="^(1280:720|720:1280|1104:832|832:1104|960:960)$")
    expression_intensity: int = Field(default=3, ge=1, le=5)
    seed: int | None = Field(default=None, ge=0, le=4294967295)
    approve_paid_generation: bool = False

@app.post("/projects/{project_id}/shots/{shot_id}/character-performance")
async def submit_character_performance(project_id: str, shot_id: str, payload: CharacterPerformanceRequest):
    """Apply a reference actor performance to an approved character image/video via Runway Act-Two."""
    if not payload.approve_paid_generation:
        raise HTTPException(409, "Set approve_paid_generation=true to authorize paid character-performance generation.")
    from creatoros.runway_provider import RunwayProvider, RunwayProviderError
    _validate_provider_media_url(payload.character_uri)
    _validate_provider_media_url(payload.reference_video_uri)
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = await session.get(Shot, shot_id)
        scene = await session.get(Scene, shot.scene_id) if shot else None
        if not shot or not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
        if not shot.generation_approved:
            raise HTTPException(409, "Approve this shot before paid character-performance generation")
    try:
        result = await RunwayProvider().create_character_performance(
            character_type=payload.character_type, character_uri=payload.character_uri,
            reference_video_uri=payload.reference_video_uri, ratio=payload.ratio,
            expression_intensity=payload.expression_intensity, seed=payload.seed)
        return {"project_id": project_id, "shot_id": shot_id, "provider": "runway",
                "model": "act_two", **result}
    except RunwayProviderError as exc:
        raise HTTPException(502, str(exc))

@app.get("/projects/{project_id}/shots/{shot_id}/character-performance/{task_id}")
async def get_character_performance(project_id: str, shot_id: str, task_id: str):
    from creatoros.runway_provider import RunwayProvider, RunwayProviderError
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = await session.get(Shot, shot_id)
        scene = await session.get(Scene, shot.scene_id) if shot else None
        if not shot or not scene or scene.project_id != project_id:
            raise HTTPException(404, "Shot not found in this project")
    try:
        return {"project_id": project_id, "shot_id": shot_id, "provider": "runway",
                **await RunwayProvider().get_task(task_id)}
    except RunwayProviderError as exc:
        raise HTTPException(502, str(exc))


class ProjectAssetRegister(BaseModel):
    file_path: str = Field(min_length=1, max_length=1000)
    label: str = Field(min_length=1, max_length=240)
    kind: str = Field(default="generated_asset", pattern="^(generated_asset|character_image|location_image|prop_image|video|audio|model|texture|reference)$")
    provider: str = Field(min_length=1, max_length=80)
    task_id: str | None = Field(default=None, max_length=240)
    source_url: str | None = Field(default=None, max_length=2048)
    license: str | None = Field(default=None, max_length=500)
    shot_id: str | None = Field(default=None, max_length=36)
    approved: bool = False


@app.post("/projects/{project_id}/assets/register-local", status_code=201)
async def register_project_asset(project_id: str, payload: ProjectAssetRegister):
    """Register a file already archived under this project's media directory."""
    from pathlib import Path
    from creatoros.asset_registry import inspect_project_asset
    from creatoros.media_pipeline import MediaIngestError

    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = None
        if payload.shot_id:
            shot = await session.get(Shot, payload.shot_id)
            scene = await session.get(Scene, shot.scene_id) if shot else None
            if not shot or not scene or scene.project_id != project_id:
                raise HTTPException(404, "Shot not found in this project")
        try:
            info = inspect_project_asset(
                payload.file_path, Path(settings.media_storage_dir),
                project_id, settings.media_max_bytes
            )
        except MediaIngestError as exc:
            raise HTTPException(422, str(exc))
        asset_id = str(uuid4())
        metadata = {
            "provider": payload.provider,
            "task_id": payload.task_id,
            "source_url": payload.source_url,
            "license": payload.license,
            "storage": "local_project_media",
            "filename": info["filename"],
            "extension": info["extension"],
            "content_type": info["content_type"],
            "size_bytes": info["size_bytes"],
            "sha256": info["sha256"],
        }
        row = ReferenceAsset(
            id=asset_id, project_id=project_id, kind=payload.kind,
            label=payload.label, uri=info["uri"], approved=payload.approved,
            metadata_json=metadata,
        )
        session.add(row)
        if shot:
            shot.reference_asset_ids = list(shot.reference_asset_ids or []) + [asset_id]
        await session.commit()
        return {
            "id": asset_id, "project_id": project_id,
            "shot_id": payload.shot_id, "label": row.label,
            "kind": row.kind, "uri": row.uri,
            "approved": row.approved, "metadata": metadata,
        }


@app.get("/projects/{project_id}/assets")
async def list_project_assets(project_id: str):
    """List project assets with provider provenance and integrity metadata."""
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        rows = list((await session.scalars(
            select(ReferenceAsset).where(ReferenceAsset.project_id == project_id)
            .order_by(ReferenceAsset.created_at.desc())
        )).all())
        return {"project_id": project_id, "count": len(rows), "assets": [
            {"id": row.id, "label": row.label, "kind": row.kind,
             "uri": row.uri, "approved": row.approved,
             "metadata": row.metadata_json, "created_at": row.created_at}
            for row in rows
        ]}


class MeshyArchiveRequest(BaseModel):
    format: str = Field(default="glb", pattern="^(glb|fbx|obj|usdz)$")
    label: str = Field(default="Meshy generated asset", min_length=1, max_length=240)
    license: str | None = Field(default=None, max_length=500)
    shot_id: str | None = Field(default=None, max_length=36)
    approved: bool = False


@app.post("/projects/{project_id}/assets/archive/meshy/{task_id}", status_code=201)
async def archive_meshy_asset(project_id: str, task_id: str, payload: MeshyArchiveRequest,
                              x_creatoros_key: str | None = Header(default=None)):
    """Fetch a completed Meshy task, safely archive one selected model, and register it."""
    _check_mcp_api_key(x_creatoros_key)
    if not payload.approved:
        raise HTTPException(409, "Explicit approval is required to import this provider asset")
    from pathlib import Path
    from creatoros.meshy_provider import MeshyError, get_meshy_task
    from creatoros.asset_registry import download_provider_asset, inspect_project_asset
    from creatoros.media_pipeline import MediaIngestError

    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = None
        if payload.shot_id:
            shot = await session.get(Shot, payload.shot_id)
            scene = await session.get(Scene, shot.scene_id) if shot else None
            if not shot or not scene or scene.project_id != project_id:
                raise HTTPException(404, "Shot not found in this project")
        try:
            result = await get_meshy_task(task_id)
            task = result.get("task") or {}
            status = str(task.get("status", "")).upper()
            if status != "SUCCEEDED":
                raise HTTPException(409, f"Meshy task is not complete: {status or 'unknown'}")
            # Meshy v2 Tasks nests generated files under output.model_urls.
            # Keep the top-level fallback for older task response variants.
            output = task.get("output") or {}
            model_urls = (output.get("model_urls") if isinstance(output, dict) else None) or task.get("model_urls") or {}
            source_url = model_urls.get(payload.format) if isinstance(model_urls, dict) else None
            if not source_url:
                raise HTTPException(404, f"Meshy task has no {payload.format} output")
            root = Path(settings.media_storage_dir).resolve()
            relative_path = f"generated/meshy-{task_id}.{payload.format}"
            destination = root / project_id / relative_path
            info = await download_provider_asset(
                source_url, "meshy", destination, settings.media_max_bytes
            )
            checked = inspect_project_asset(
                relative_path, root, project_id, settings.media_max_bytes
            )
            asset_id = str(uuid4())
            metadata = {
                "provider": "meshy", "task_id": task_id,
                "source_url": __import__("urllib.parse", fromlist=["urlsplit"]).urlsplit(source_url)._replace(query="", fragment="").geturl(), "license": payload.license,
                "storage": "local_project_media",
                "filename": checked["filename"], "extension": checked["extension"],
                "content_type": checked["content_type"],
                "size_bytes": checked["size_bytes"], "sha256": checked["sha256"],
            }
            row = ReferenceAsset(
                id=asset_id, project_id=project_id, kind="model",
                label=payload.label, uri=info["uri"],
                approved=False, metadata_json=metadata,
            )
            session.add(row)
            if shot:
                shot.reference_asset_ids = list(shot.reference_asset_ids or []) + [asset_id]
            await session.commit()
            return {"id": asset_id, "project_id": project_id,
                    "shot_id": payload.shot_id, "status": "archived",
                    "label": row.label, "uri": row.uri, "metadata": metadata}
        except HTTPException:
            raise
        except (MeshyError, MediaIngestError) as exc:
            raise HTTPException(502, str(exc))


class ComfyUIArchiveRequest(BaseModel):
    node_id: str = Field(min_length=1, max_length=80)
    filename: str = Field(min_length=1, max_length=240)
    subfolder: str = Field(default="", max_length=500)
    output_type: str = Field(default="output", pattern="^(output|temp|input)$")
    label: str = Field(default="ComfyUI generated image", min_length=1, max_length=240)
    kind: str = Field(default="generated_asset", pattern="^(generated_asset|character_image|location_image|prop_image|texture|reference)$")
    license: str | None = Field(default=None, max_length=500)
    shot_id: str | None = Field(default=None, max_length=36)
    approved: bool = False


@app.post("/projects/{project_id}/assets/archive/comfyui/{prompt_id}", status_code=201)
async def archive_comfyui_image(project_id: str, prompt_id: str, payload: ComfyUIArchiveRequest,
                                x_creatoros_key: str | None = Header(default=None)):
    """Import one image confirmed in ComfyUI history into project asset storage."""
    _check_mcp_api_key(x_creatoros_key)
    if not payload.approved:
        raise HTTPException(409, "Explicit approval is required to import this provider asset")
    from pathlib import Path
    from creatoros.comfyui_provider import (
        ComfyUIError, get_workflow_history, list_history_images, download_history_image
    )
    from creatoros.asset_registry import inspect_project_asset
    from creatoros.media_pipeline import MediaIngestError

    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        shot = None
        if payload.shot_id:
            shot = await session.get(Shot, payload.shot_id)
            scene = await session.get(Scene, shot.scene_id) if shot else None
            if not shot or not scene or scene.project_id != project_id:
                raise HTTPException(404, "Shot not found in this project")
        try:
            history = await get_workflow_history(prompt_id)
            selections = list_history_images(history)
            selection = {
                "node_id": payload.node_id, "filename": payload.filename,
                "subfolder": payload.subfolder, "type": payload.output_type,
            }
            if selection not in selections:
                raise HTTPException(404, "Selected image is not present in this ComfyUI task history")
            suffix = Path(payload.filename).suffix.lower()
            root = Path(settings.media_storage_dir).resolve()
            import hashlib
            selection_key = f"{payload.subfolder}/{payload.filename}".encode("utf-8")
            unique_name = hashlib.sha256(selection_key).hexdigest()[:12]
            relative_path = f"generated/comfyui-{prompt_id}-{payload.node_id}-{unique_name}{suffix}"
            destination = root / project_id / relative_path
            await download_history_image(
                prompt_id, selection, destination, min(settings.media_max_bytes, 100_000_000)
            )
            checked = inspect_project_asset(
                relative_path, root, project_id, min(settings.media_max_bytes, 100_000_000)
            )
            asset_id = str(uuid4())
            metadata = {
                "provider": "comfyui", "task_id": prompt_id,
                "source_url": None, "license": payload.license,
                "node_id": payload.node_id, "source_filename": payload.filename,
                "source_subfolder": payload.subfolder, "source_type": payload.output_type,
                "storage": "local_project_media",
                "filename": checked["filename"], "extension": checked["extension"],
                "content_type": checked["content_type"],
                "size_bytes": checked["size_bytes"], "sha256": checked["sha256"],
            }
            row = ReferenceAsset(
                id=asset_id, project_id=project_id, kind=payload.kind,
                label=payload.label, uri=checked["uri"],
                approved=False, metadata_json=metadata,
            )
            session.add(row)
            if shot:
                shot.reference_asset_ids = list(shot.reference_asset_ids or []) + [asset_id]
            await session.commit()
            return {"id": asset_id, "project_id": project_id,
                    "shot_id": payload.shot_id, "status": "archived",
                    "label": row.label, "uri": row.uri, "metadata": metadata}
        except HTTPException:
            raise
        except (ComfyUIError, MediaIngestError) as exc:
            raise HTTPException(502, str(exc))
