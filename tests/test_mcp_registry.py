import httpx
import pytest

from creatoros.mcp_registry import MCPRegistryError, search_registry


def test_search_requires_three_characters():
    with pytest.raises(MCPRegistryError, match="3 characters"):
        import asyncio
        asyncio.run(search_registry("ab"))


@pytest.mark.asyncio
async def test_search_normalizes_active_results_and_never_enables_execution(monkeypatch):
    payload = {
        "servers": [
            {
                "server": {
                    "name": "io.github.example/blender",
                    "description": "Blender tools",
                    "version": "1.2.0",
                    "repository": {"url": "https://github.com/example/blender-mcp"},
                    "remotes": [{"url": "https://mcp.example.com/mcp"}],
                    "packages": [{"registryType": "npm", "identifier": "@example/blender", "version": "1.2.0"}],
                },
                "_meta": {"io.modelcontextprotocol.registry/official": {"status": "active", "isLatest": True}},
            },
            {
                "server": {"name": "io.github.example/old"},
                "_meta": {"io.modelcontextprotocol.registry/official": {"status": "deleted"}},
            },
        ],
        "metadata": {"nextCursor": "opaque-cursor"},
    }

    class FakeResponse:
        def raise_for_status(self): pass
        def json(self): return payload

    class FakeClient:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, path, params):
            assert path == "/v0.1/servers"
            assert params["version"] == "latest"
            assert params["search"] == "blender"
            return FakeResponse()

    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    result = await search_registry(" blender ")
    assert result["count"] == 1
    item = result["results"][0]
    assert item["name"] == "io.github.example/blender"
    assert item["remote_hosts"] == ["mcp.example.com"]
    assert item["execution_enabled"] is False
    assert item["trust_state"] == "unreviewed"
    assert result["next_cursor"] == "opaque-cursor"


@pytest.mark.asyncio
async def test_invalid_limit_is_rejected():
    with pytest.raises(MCPRegistryError, match="Limit"):
        await search_registry("blender", 101)


@pytest.mark.asyncio
async def test_registry_failure_is_reported_without_leaking_details(monkeypatch):
    class FakeClient:
        def __init__(self, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): pass
        async def get(self, *args, **kwargs):
            raise httpx.ConnectError("internal details")
    monkeypatch.setattr(httpx, "AsyncClient", FakeClient)
    with pytest.raises(MCPRegistryError, match="temporarily unavailable"):
        await search_registry("blender")
