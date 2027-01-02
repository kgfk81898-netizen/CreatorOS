import pytest

from creatoros import litellm_provider
from creatoros.litellm_provider import LiteLLMAgentProvider, LiteLLMProviderError


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class FakeAsyncClient:
    last_call = None

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def post(self, url, *, json, headers):
        type(self).last_call = {"url": url, "json": json, "headers": headers}
        return FakeResponse({
            "choices": [{"message": {"content": (
                '{"summary":"draft","deliverables":{"script":"scene"},'
                '"decisions":[],"assumptions":[],"risks":[],"next_actions":[]}'
            )}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8, "total_tokens": 20},
        })


def test_litellm_requires_gateway_and_model(monkeypatch):
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "")
    with pytest.raises(LiteLLMProviderError, match="CREATOROS_LITELLM_BASE_URL"):
        LiteLLMAgentProvider()


@pytest.mark.asyncio
async def test_litellm_provider_uses_openai_compatible_endpoint(monkeypatch):
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "http://localhost:4000")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "creative-planner")
    monkeypatch.setattr(litellm_provider.settings, "litellm_api_key", "virtual-test-key")
    monkeypatch.setattr(litellm_provider.httpx, "AsyncClient", FakeAsyncClient)

    result = await LiteLLMAgentProvider().generate(
        task_type="screenplay", prompt="Write a scene", options={}
    )

    assert result["provider"] == "litellm-gateway"
    assert result["model"] == "creative-planner"
    assert result["usage"]["total_tokens"] == 20
    assert FakeAsyncClient.last_call["url"] == "http://localhost:4000/v1/chat/completions"
    assert FakeAsyncClient.last_call["headers"]["Authorization"] == "Bearer virtual-test-key"
    assert FakeAsyncClient.last_call["json"]["response_format"] == {"type": "json_object"}


@pytest.mark.asyncio
async def test_litellm_provider_accepts_base_url_already_ending_in_v1(monkeypatch):
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "http://localhost:4000/v1")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "creative-planner")
    monkeypatch.setattr(litellm_provider.settings, "litellm_api_key", "")
    monkeypatch.setattr(litellm_provider.httpx, "AsyncClient", FakeAsyncClient)

    await LiteLLMAgentProvider().generate(task_type="research", prompt="Research", options={})
    assert FakeAsyncClient.last_call["url"] == "http://localhost:4000/v1/chat/completions"
    assert "Authorization" not in FakeAsyncClient.last_call["headers"]


def test_runner_prefers_litellm_when_configured(monkeypatch):
    from creatoros import runner
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "http://localhost:4000")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "creative-planner")
    monkeypatch.setattr(litellm_provider.settings, "ollama_base_url", "http://localhost:11434")
    provider = runner.build_agent_provider()
    assert isinstance(provider, LiteLLMAgentProvider)


@pytest.mark.asyncio
async def test_ai_models_endpoint_reports_configuration_without_secrets(monkeypatch):
    import httpx
    from creatoros import main
    monkeypatch.setattr(main.settings, "api_key", "test-api-key")
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "http://gateway:4000")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "creative-planner")
    monkeypatch.setattr(litellm_provider.settings, "litellm_api_key", "must-not-leak")
    monkeypatch.setattr(litellm_provider.settings, "ollama_base_url", "")

    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/ai/models", headers={"X-CreatorOS-Key": "test-api-key"}
        )
    assert response.status_code == 200
    body = response.json()
    assert body["selected_provider"] == "litellm"
    assert body["models"][0]["model"] == "creative-planner"
    assert "must-not-leak" not in response.text
    assert body["models"][0]["verification"] == "configuration_only"


class FakeHealthResponse:
    def raise_for_status(self):
        return None

    def json(self):
        return {"data": [{"id": "creative-planner"}]}


class FakeHealthClient:
    requested_urls = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, **kwargs):
        type(self).requested_urls.append(url)
        return FakeHealthResponse()


@pytest.mark.asyncio
async def test_model_health_checks_configured_gateway_without_inference(monkeypatch):
    import httpx
    from creatoros import main
    monkeypatch.setattr(main.settings, "api_key", "test-api-key")
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "http://gateway:4000/v1")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "creative-planner")
    monkeypatch.setattr(litellm_provider.settings, "litellm_api_key", "gateway-key")
    FakeHealthClient.requested_urls = []

    transport = httpx.ASGITransport(app=main.app)
    real_async_client = httpx.AsyncClient
    async with real_async_client(transport=transport, base_url="http://test") as client:
        monkeypatch.setattr(litellm_provider.httpx, "AsyncClient", FakeHealthClient)
        response = await client.get(
            "/ai/models/health", headers={"X-CreatorOS-Key": "test-api-key"}
        )
    assert response.status_code == 200
    assert response.json()["all_reachable"] is True
    assert response.json()["checks"][0]["available_model_count"] == 1
    assert FakeHealthClient.requested_urls == ["http://gateway:4000/v1/models"]


def test_litellm_routes_research_and_screenplay_to_specialist_models(monkeypatch):
    monkeypatch.setattr(litellm_provider.settings, "litellm_base_url", "http://localhost:4000")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model", "general-model")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model_research", "research-model")
    monkeypatch.setattr(litellm_provider.settings, "litellm_model_writing", "writing-model")
    provider = LiteLLMAgentProvider()
    assert provider._model_for_task("research") == "research-model"
    assert provider._model_for_task("screenplay") == "writing-model"
    assert provider._model_for_task("sound_plan") == "general-model"
