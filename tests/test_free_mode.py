"""Regression tests for the free-only deployment boundary."""
import pytest
from httpx import ASGITransport, AsyncClient

from creatoros.free_app import app


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path,method,payload",
    [
        ("/integrations/meshy/text-to-3d", "POST", {"prompt": "test"}),
        ("/mcp/servers", "GET", None),
        ("/ai/models", "GET", None),
        ("/research/search", "POST", {"query": "test"}),
        ("/projects/demo/shots/demo/generate", "POST", None),
        ("/projects/demo/shots/demo/generation", "GET", None),
        ("/projects/demo/shots/demo/approve-generation", "POST", {"estimated_cost_usd": 1}),
    ],
)
async def test_paid_and_unrestricted_routes_are_blocked(path, method, payload):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.request(method, path, json=payload)
    assert response.status_code == 403
    assert "free-only" in response.json()["error"].lower()


@pytest.mark.asyncio
async def test_free_tools_status_is_available():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/free-tools")
    assert response.status_code == 200
    assert response.json()["policy"] == "free-only"

@pytest.mark.asyncio
async def test_paid_integration_detail_is_hidden():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/integrations/meshy")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_integration_catalog_only_lists_free_local_tools():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/integrations")
    assert response.status_code == 200
    ids = {item["id"] for item in response.json()["integrations"]}
    assert "comfyui" in ids
    assert "ollama" in ids
    assert "meshy" not in ids
    assert "fal" not in ids


@pytest.mark.asyncio
async def test_local_diagnostics_are_exposed():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        status = await client.get("/free-tools/local-status")
        capabilities = await client.get("/free-tools/comfyui/capabilities")
    assert status.status_code == 200
    assert capabilities.status_code == 200
    assert capabilities.json()["connected"] is False


@pytest.mark.asyncio
async def test_creative_assistant_does_not_fall_back_to_cloud_or_mock(monkeypatch):
    from creatoros.config import settings
    monkeypatch.setattr(settings, "ollama_base_url", "")
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/ai/creative-assistant", json={"message": "Help me develop a film idea"})
    assert response.status_code == 503
    assert "غير متصل" in response.json()["detail"]


@pytest.mark.asyncio
async def test_gpu_worker_rejects_missing_bearer_token():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/free-tools/gpu/worker/claim")
    assert response.status_code == 401
    assert "token" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_gpu_worker_token_cannot_be_issued_without_owner_session():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/free-tools/gpu/worker-token", json={})
    assert response.status_code in {401, 403}


def test_kaggle_gpu_worker_script_has_valid_python_syntax():
    from pathlib import Path
    worker = Path(__file__).resolve().parents[1] / "workers" / "kaggle_gpu_worker.py"
    compile(worker.read_text(encoding="utf-8"), str(worker), "exec")


@pytest.mark.asyncio
async def test_free_ai_provider_status_is_owner_only():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/free-tools/ai/providers")
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_free_ai_chat_is_owner_only():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post("/free-tools/ai/chat", json={"prompt": "Write a film logline"})
    assert response.status_code == 403


def test_free_ai_provider_status_never_exposes_credentials(monkeypatch):
    from creatoros.free_ai import provider_status
    monkeypatch.setenv("CREATOROS_GROQ_API_KEY", "test-secret-value")
    providers = provider_status()
    groq = next(item for item in providers if item["id"] == "groq")
    assert groq["configured"] is True
    assert "test-secret-value" not in str(providers)


def test_cohere_trial_provider_can_be_configured(monkeypatch):
    from creatoros.free_ai import provider_status
    monkeypatch.setenv("CREATOROS_COHERE_API_KEY", "cohere-test-key")
    providers = provider_status()
    cohere = next(item for item in providers if item["id"] == "cohere")
    assert cohere["configured"] is True
    assert "cohere-test-key" not in str(providers)


def test_nvidia_provider_is_optional_and_never_exposes_credentials(monkeypatch):
    from creatoros.free_ai import provider_status
    monkeypatch.setenv("CREATOROS_NVIDIA_API_KEY", "nvidia-secret-test")
    providers = provider_status()
    nvidia = next(item for item in providers if item["id"] == "nvidia")
    assert nvidia["configured"] is True
    assert "nvidia-secret-test" not in str(providers)
