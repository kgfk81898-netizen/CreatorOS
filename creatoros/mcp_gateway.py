"""Safe, project-configured MCP client gateway.

Only servers declared in CREATOROS_MCP_SERVERS are reachable. Tool execution is
restricted to each server's explicit allowlist; high-impact tools require a
separate approval flag on every call.
"""
from __future__ import annotations

import asyncio
import json
import os
from typing import Any
from urllib.parse import urlparse


class MCPGatewayError(ValueError):
    pass


def _server_configs() -> list[dict[str, Any]]:
    raw = os.getenv("CREATOROS_MCP_SERVERS", "[]")
    try:
        rows = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise MCPGatewayError("CREATOROS_MCP_SERVERS must be valid JSON") from exc
    if not isinstance(rows, list):
        raise MCPGatewayError("CREATOROS_MCP_SERVERS must be a JSON array")
    validated = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise MCPGatewayError("Each MCP server entry must be an object")
        server_id = row.get("id")
        url = row.get("url")
        if not isinstance(server_id, str) or not server_id or server_id in seen:
            raise MCPGatewayError("Every MCP server needs a unique non-empty id")
        if not isinstance(url, str):
            raise MCPGatewayError(f"MCP server {server_id} needs a URL")
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise MCPGatewayError(f"MCP server {server_id} URL must use HTTP or HTTPS")
        if parsed.username or parsed.password or parsed.fragment:
            raise MCPGatewayError("Credentials and fragments must not be embedded in MCP URLs")
        if parsed.scheme != "https" and parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise MCPGatewayError("Non-local MCP servers must use HTTPS")
        allowed = row.get("allowed_tools", [])
        approval = row.get("approval_required_tools", [])
        if not isinstance(allowed, list) or not all(isinstance(x, str) for x in allowed):
            raise MCPGatewayError("allowed_tools must be a list of tool names")
        if not isinstance(approval, list) or not all(isinstance(x, str) for x in approval):
            raise MCPGatewayError("approval_required_tools must be a list of tool names")
        if not set(approval).issubset(set(allowed)):
            raise MCPGatewayError("Approval-required tools must also be allowlisted")
        seen.add(server_id)
        validated.append({
            "id": server_id,
            "name": str(row.get("name") or server_id),
            "url": url,
            "allowed_tools": allowed,
            "approval_required_tools": approval,
            "enabled": row.get("enabled", True) is True,
        })
    return validated


def list_mcp_servers() -> list[dict[str, Any]]:
    """Return configured server metadata without exposing URLs or secrets."""
    return [{
        "id": row["id"],
        "name": row["name"],
        "enabled": row["enabled"],
        "allowed_tool_count": len(row["allowed_tools"]),
        "approval_required_tools": row["approval_required_tools"],
        "transport": "streamable_http",
    } for row in _server_configs()]


def _get_server(server_id: str) -> dict[str, Any]:
    for row in _server_configs():
        if row["id"] == server_id and row["enabled"]:
            return row
    raise MCPGatewayError("MCP server is not configured or enabled")


async def discover_mcp_tools(server_id: str) -> list[dict[str, Any]]:
    """Discover only tools explicitly allowed by the project configuration."""
    from mcp import Client

    row = _get_server(server_id)
    async with asyncio.timeout(20):
        async with Client(row["url"], read_timeout_seconds=20) as client:
            result = await client.list_tools()
    tools = []
    for item in result.tools:
        if item.name not in row["allowed_tools"]:
            continue
        tools.append({
            "name": item.name,
            "title": getattr(item, "title", None),
            "description": item.description,
            "input_schema": item.input_schema,
            "requires_approval": item.name in row["approval_required_tools"],
        })
    return tools


def _json_safe_result(result: Any) -> dict[str, Any]:
    structured = getattr(result, "structured_content", None)
    if structured is not None:
        return {"is_error": bool(result.is_error), "structured_content": structured}
    content = []
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text is not None:
            content.append({"type": "text", "text": text[:20000]})
        else:
            content.append({"type": type(block).__name__})
    return {"is_error": bool(getattr(result, "is_error", False)), "content": content}


async def call_mcp_tool(
    server_id: str,
    tool_name: str,
    arguments: dict[str, Any],
    *,
    approved: bool = False,
) -> dict[str, Any]:
    """Invoke one allowlisted tool; paid/destructive tools need per-call approval."""
    if not isinstance(arguments, dict):
        raise MCPGatewayError("Tool arguments must be a JSON object")
    if len(json.dumps(arguments, ensure_ascii=False).encode("utf-8")) > 64000:
        raise MCPGatewayError("Tool arguments exceed the 64 KB limit")
    row = _get_server(server_id)
    if tool_name not in row["allowed_tools"]:
        raise MCPGatewayError("Tool is not allowlisted for this MCP server")
    if tool_name in row["approval_required_tools"] and approved is not True:
        raise MCPGatewayError("This tool requires explicit approval for this call")
    from mcp import Client

    async with asyncio.timeout(120):
        async with Client(row["url"], read_timeout_seconds=120) as client:
            result = await client.call_tool(tool_name, arguments)
    return _json_safe_result(result)
