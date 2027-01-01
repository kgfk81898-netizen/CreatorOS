"""Brave Search adapter for sourced project research.

This adapter searches and normalizes result metadata only. It does not fetch
or verify full page contents; that belongs to a separate SSRF-safe fetcher.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import httpx

from creatoros.config import settings

BRAVE_SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"


class ResearchProviderError(RuntimeError):
    pass


def _clean_result(item: dict[str, Any]) -> dict[str, Any] | None:
    url = item.get("url")
    title = item.get("title")
    if not isinstance(url, str) or not url.startswith(("https://", "http://")):
        return None
    if not isinstance(title, str) or not title.strip():
        return None
    profile = item.get("profile") or {}
    return {
        "title": title.strip()[:500],
        "url": url,
        "description": str(item.get("description") or "")[:3000],
        "published": item.get("page_age") or item.get("published"),
        "site_name": profile.get("long_name") or profile.get("name"),
        "source_type": "brave_web_search",
    }


class BraveSearchProvider:
    def __init__(self) -> None:
        if not settings.brave_search_api_key.strip():
            raise ResearchProviderError(
                "Set CREATOROS_BRAVE_SEARCH_API_KEY to enable web research"
            )
        self.api_key = settings.brave_search_api_key.strip()
        self.timeout = httpx.Timeout(settings.brave_search_timeout_seconds, connect=8)

    async def search(
        self,
        query: str,
        *,
        count: int = 10,
        country: str = "CA",
        search_lang: str = "en",
        freshness: str | None = None,
    ) -> dict[str, Any]:
        query = query.strip()
        if not query or len(query) > 600:
            raise ResearchProviderError("Query must contain 1-600 characters")
        if not 1 <= count <= 20:
            raise ResearchProviderError("count must be between 1 and 20")
        if len(country) != 2 or not country.isalpha():
            raise ResearchProviderError("country must be a two-letter country code")
        if not 2 <= len(search_lang) <= 8 or not search_lang.replace("-", "").isalpha():
            raise ResearchProviderError("search_lang must be a valid language code")
        if freshness not in {None, "pd", "pw", "pm", "py"}:
            raise ResearchProviderError("freshness must be pd, pw, pm, or py")

        params: dict[str, Any] = {
            "q": query,
            "count": count,
            "country": country.upper(),
            "search_lang": search_lang.lower(),
            "safesearch": "moderate",
        }
        if freshness:
            params["freshness"] = freshness

        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.get(
                    BRAVE_SEARCH_URL,
                    params=params,
                    headers={
                        "Accept": "application/json",
                        "X-Subscription-Token": self.api_key,
                    },
                )
                response.raise_for_status()
                payload = response.json()
        except httpx.TimeoutException as exc:
            raise ResearchProviderError("Brave Search request timed out") from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401 or status == 403:
                message = "Brave Search rejected the API key or plan permissions"
            elif status == 429:
                message = "Brave Search rate or quota limit reached"
            else:
                message = f"Brave Search returned HTTP {status}"
            raise ResearchProviderError(message) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise ResearchProviderError("Brave Search network or response error") from exc

        web = payload.get("web") or {}
        raw_results = web.get("results") or []
        results = [
            cleaned for item in raw_results
            if isinstance(item, dict)
            for cleaned in [_clean_result(item)]
            if cleaned is not None
        ]
        return {
            "provider": "brave",
            "query": query,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "country": country.upper(),
            "search_lang": search_lang.lower(),
            "count": len(results),
            "results": results,
            "provenance_note": (
                "Search metadata and snippets only. Full page content has not "
                "been fetched or independently verified."
            ),
        }
