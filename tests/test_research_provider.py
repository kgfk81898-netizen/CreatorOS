import pytest

from creatoros import research_provider
from creatoros.research_provider import BraveSearchProvider, ResearchProviderError


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self._payload = payload
        self.status_code = status_code

    def raise_for_status(self):
        if self.status_code >= 400:
            import httpx
            request = httpx.Request("GET", "https://api.search.brave.com/res/v1/web/search")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("error", request=request, response=response)

    def json(self):
        return self._payload


class FakeAsyncClient:
    last_call = None
    response = None

    def __init__(self, *args, **kwargs):
        self.kwargs = kwargs

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def get(self, url, *, params, headers):
        type(self).last_call = {"url": url, "params": params, "headers": headers}
        return type(self).response


@pytest.mark.asyncio
async def test_brave_search_normalizes_results_and_keeps_provenance(monkeypatch):
    monkeypatch.setattr(research_provider.settings, "brave_search_api_key", "test-secret")
    monkeypatch.setattr(research_provider.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.response = FakeResponse({
        "web": {"results": [
            {"title": "Official documentation", "url": "https://example.com/docs",
             "description": "A useful source", "page_age": "2026-12-30",
             "profile": {"long_name": "Example"}},
            {"title": "Invalid scheme", "url": "javascript:alert(1)"},
            {"url": "https://example.com/no-title"},
        ]}
    })

    result = await BraveSearchProvider().search(
        "creator tools", country="CA", search_lang="en", freshness="pw"
    )

    assert result["provider"] == "brave"
    assert result["count"] == 1
    assert result["results"][0]["site_name"] == "Example"
    assert result["results"][0]["url"] == "https://example.com/docs"
    assert "not been fetched" in result["provenance_note"]
    assert FakeAsyncClient.last_call["headers"]["X-Subscription-Token"] == "test-secret"
    assert FakeAsyncClient.last_call["params"]["country"] == "CA"
    assert FakeAsyncClient.last_call["params"]["freshness"] == "pw"


def test_brave_search_requires_server_side_key(monkeypatch):
    monkeypatch.setattr(research_provider.settings, "brave_search_api_key", "")
    with pytest.raises(ResearchProviderError, match="CREATOROS_BRAVE_SEARCH_API_KEY"):
        BraveSearchProvider()


@pytest.mark.asyncio
async def test_brave_search_rejects_invalid_query_and_freshness(monkeypatch):
    monkeypatch.setattr(research_provider.settings, "brave_search_api_key", "test-secret")
    provider = BraveSearchProvider()
    with pytest.raises(ResearchProviderError, match="1-600"):
        await provider.search(" ")
    with pytest.raises(ResearchProviderError, match="freshness"):
        await provider.search("valid query", freshness="all_time")


@pytest.mark.asyncio
async def test_brave_search_maps_quota_errors(monkeypatch):
    monkeypatch.setattr(research_provider.settings, "brave_search_api_key", "test-secret")
    monkeypatch.setattr(research_provider.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.response = FakeResponse({}, status_code=429)
    with pytest.raises(ResearchProviderError, match="quota limit"):
        await BraveSearchProvider().search("valid query")


@pytest.mark.asyncio
async def test_research_endpoint_requires_api_key_and_returns_search_pack(monkeypatch):
    import httpx
    from creatoros import main
    from creatoros.research_provider import BraveSearchProvider

    monkeypatch.setattr(main.settings, "api_key", "test-api-key")
    monkeypatch.setattr(research_provider.settings, "brave_search_api_key", "test-brave-key")

    async def fake_search(self, query, **kwargs):
        return {
            "provider": "brave",
            "query": query,
            "retrieved_at": "2026-12-31T00:00:00+00:00",
            "count": 1,
            "results": [{"title": "Source", "url": "https://example.com"}],
        }

    monkeypatch.setattr(BraveSearchProvider, "search", fake_search)
    transport = httpx.ASGITransport(app=main.app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        denied = await client.post("/research/search", json={"query": "test"})
        assert denied.status_code == 401
        response = await client.post(
            "/research/search",
            headers={"X-CreatorOS-Key": "test-api-key"},
            json={"query": "test", "country": "CA"},
        )
    assert response.status_code == 200
    assert response.json()["provider"] == "brave"
    assert response.json()["results"][0]["url"] == "https://example.com"


@pytest.mark.asyncio
async def test_brave_llm_context_returns_extracted_snippets_with_sources(monkeypatch):
    monkeypatch.setattr(research_provider.settings, "brave_search_api_key", "test-secret")
    monkeypatch.setattr(research_provider.httpx, "AsyncClient", FakeAsyncClient)
    FakeAsyncClient.response = FakeResponse({
        "grounding": {"generic": [{
            "url": "https://example.com/research",
            "title": "Research source",
            "snippets": ["Extracted evidence paragraph"],
        }]},
        "sources": {
            "https://example.com/research": {
                "title": "Research source", "hostname": "example.com"
            }
        },
    })

    result = await BraveSearchProvider().context("research query")

    assert result["mode"] == "llm_context"
    assert result["source_count"] == 1
    assert result["sources"][0]["snippets"] == ["Extracted evidence paragraph"]
    assert FakeAsyncClient.last_call["url"].endswith("/res/v1/llm/context")
