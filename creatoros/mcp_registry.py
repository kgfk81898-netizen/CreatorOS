"""Read-only discovery client for the official MCP server registry.

Discovery is metadata-only: results are never installed, trusted, or executed
automatically. Every candidate must be reviewed and separately configured in
the allowlisted MCP gateway before its tools can run.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

import httpx

REGISTRY_BASE = "https://registry.modelcontextprotocol.io"
REGISTRY_PATH = "/v0.1/servers"


class MCPRegistryError(RuntimeError):
    pass


def _safe_remote_hosts(server: dict[str, Any]) -> list[str]:
    hosts: list[str] = []
    for remote in server.get("remotes", []) or []:
        if not isinstance(remote, dict):
            continue
        url = remote.get("url")
        if not isinstance(url, str):
            continue
        parsed = urlparse(url)
        if parsed.scheme == "https" and parsed.hostname:
            hosts.append(parsed.hostname.lower())
    return sorted(set(hosts))


def _normalize_entry(entry: Any) -> dict[str, Any] | None:
    if not isinstance(entry, dict):
        return None
    server = entry.get("server", entry)
    if not isinstance(server, dict):
        return None
    name = server.get("name")
    if not isinstance(name, str) or not name.strip():
        return None
    meta = entry.get("_meta", {})
    official = meta.get("io.modelcontextprotocol.registry/official", {}) if isinstance(meta, dict) else {}
    status = official.get("status", "unknown") if isinstance(official, dict) else "unknown"
    packages = []
    for package in server.get("packages", []) or []:
        if not isinstance(package, dict):
            continue
        packages.append({
            "registry_type": package.get("registryType"),
            "identifier": package.get("identifier"),
            "version": package.get("version"),
        })
    return {
        "name": name[:240],
        "description": str(server.get("description") or "")[:1200],
        "version": str(server.get("version") or "")[:80],
        "status": str(status)[:40],
        "is_latest": bool(official.get("isLatest", False)) if isinstance(official, dict) else False,
        "repository": (server.get("repository") or {}).get("url")
            if isinstance(server.get("repository"), dict) else None,
        "remote_hosts": _safe_remote_hosts(server),
        "packages": packages[:12],
        "discovery_source": "official_mcp_registry",
        "trust_state": "unreviewed",
        "execution_enabled": False,
        "review_required": True,
    }


async def search_registry(query: str, limit: int = 30) -> dict[str, Any]:
    """Search official registry metadata; never connect to discovered servers."""
    term = query.strip()
    if len(term) < 3:
        raise MCPRegistryError("Search must contain at least 3 characters")
    if len(term) > 120:
        raise MCPRegistryError("Search query is too long")
    if not 1 <= limit <= 100:
        raise MCPRegistryError("Limit must be between 1 and 100")
    params = {"search": term, "version": "latest", "limit": limit}
    try:
        async with httpx.AsyncClient(
            base_url=REGISTRY_BASE,
            timeout=httpx.Timeout(12.0, connect=4.0),
            follow_redirects=False,
            headers={"Accept": "application/json", "User-Agent": "CreatorOS-MCP-Discovery/1.0"},
        ) as client:
            response = await client.get(REGISTRY_PATH, params=params)
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise MCPRegistryError("Official MCP Registry is temporarily unavailable") from exc
    if not isinstance(payload, dict):
        raise MCPRegistryError("Official MCP Registry returned an invalid response")
    raw = payload.get("servers", [])
    results = []
    for entry in raw if isinstance(raw, list) else []:
        normalized = _normalize_entry(entry)
        if normalized and normalized["status"] == "active":
            results.append(normalized)
    metadata = payload.get("metadata", {})
    next_cursor = metadata.get("nextCursor") if isinstance(metadata, dict) else None
    return {
        "query": term,
        "source": REGISTRY_BASE,
        "count": len(results),
        "results": results,
        "next_cursor": next_cursor if isinstance(next_cursor, str) else None,
        "policy": {
            "automatic_install": False,
            "automatic_execution": False,
            "review_required": True,
            "note": "Registry metadata is self-reported. Review source, package, permissions and security before configuring an MCP server.",
        },
    }
