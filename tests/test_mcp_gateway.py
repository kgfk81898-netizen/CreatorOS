import json
import sys
import types

import pytest

from creatoros.mcp_gateway import (
    MCPGatewayError,
    call_mcp_tool,
    discover_mcp_tools,
    list_mcp_servers,
)


def _config(monkeypatch, **overrides):
    row = {
        "id": "blender",
        "name": "Blender local bridge",
        "url": "http://127.0.0.1:8765/mcp",
        "allowed_tools": ["inspect_scene", "render_scene"],
        "approval_required_tools": ["render_scene"],
        "enabled": True,
    }
    row.update(overrides)
    monkeypatch.setenv("CREATOROS_MCP_SERVERS", json.dumps([row]))


def test_server_listing_does_not_expose_endpoint(monkeypatch):
    _config(monkeypatch)
    result = list_mcp_servers()
    assert result[0]["id"] == "blender"
    assert "url" not in result[0]


def test_rejects_remote_plain_http(monkeypatch):
    _config(monkeypatch, url="http://example.com/mcp")
    with pytest.raises(MCPGatewayError, match="HTTPS"):
        list_mcp_servers()


def test_rejects_approval_tool_not_in_allowlist(monkeypatch):
    _config(monkeypatch, approval_required_tools=["delete_project"])
    with pytest.raises(MCPGatewayError, match="allowlisted"):
        list_mcp_servers()


@pytest.mark.asyncio
async def test_discovery_filters_non_allowlisted_tools(monkeypatch):
    _config(monkeypatch)

    class FakeClient:
        def __init__(self, *args, **kwargs): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *args): return None
        async def list_tools(self):
            Tool = lambda name: types.SimpleNamespace(
                name=name, title=None, description="test", input_schema={"type": "object"}
            )
            return types.SimpleNamespace(tools=[Tool("inspect_scene"), Tool("delete_everything")])

    monkeypatch.setitem(sys.modules, "mcp", types.SimpleNamespace(Client=FakeClient))
    tools = await discover_mcp_tools("blender")
    assert [tool["name"] for tool in tools] == ["inspect_scene"]


@pytest.mark.asyncio
async def test_paid_or_destructive_tool_requires_per_call_approval(monkeypatch):
    _config(monkeypatch)
    with pytest.raises(MCPGatewayError, match="explicit approval"):
        await call_mcp_tool("blender", "render_scene", {})


@pytest.mark.asyncio
async def test_unallowlisted_tool_is_never_called(monkeypatch):
    _config(monkeypatch)
    with pytest.raises(MCPGatewayError, match="not allowlisted"):
        await call_mcp_tool("blender", "delete_everything", {}, approved=True)
