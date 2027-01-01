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
