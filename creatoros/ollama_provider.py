"""Local Ollama chat provider for CreatorOS specialist agents.

No API key is used. Ollama must be running on infrastructure the CreatorOS
worker can reach, with the selected model already pulled. This adapter generates
structured production documents; it does not generate video or audio media.
"""
from __future__ import annotations

import json
from typing import Any

import httpx

from creatoros.config import settings


class OllamaProviderError(RuntimeError):
    pass


def parse_json_content(content: str) -> dict[str, Any]:
    """Parse a JSON object returned by a local model; reject prose-only output."""
    text = content.strip()
    if text.startswith("```"):
        text = text.removeprefix("```json").removeprefix("```").strip()
        if text.endswith("```"):
            text = text[:-3].strip()
    try:
        value = json.loads(text)
    except json.JSONDecodeError as exc:
        raise OllamaProviderError("Local model returned invalid JSON") from exc
    if not isinstance(value, dict):
        raise OllamaProviderError("Local model response must be a JSON object")
    return value


class OllamaAgentProvider:
    def __init__(self) -> None:
        if not settings.ollama_base_url.strip():
            raise OllamaProviderError("Set CREATOROS_OLLAMA_BASE_URL to enable local agents")
        self.base_url = settings.ollama_base_url.rstrip("/")
        self.model = settings.ollama_model
        self.timeout = httpx.Timeout(settings.ollama_timeout_seconds, connect=15)

    async def generate(
        self, *, task_type: str, prompt: str, options: dict[str, Any]
    ) -> dict[str, Any]:
        system = (
            "You are a specialist member of a professional film production team. "
            "Work only on the assigned production stage. Use the supplied project "
            "context and upstream approved or draft artifacts. Never invent sourced "
            "facts; label assumptions. Return one valid JSON object only, with keys "
            "summary, deliverables, decisions, assumptions, risks, next_actions. "
            "deliverables must be an object; decisions, assumptions, risks and "
            "next_actions must be arrays. Write artifact content in Arabic unless "
            "the task explicitly asks for English prompts."
        )
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
            "options": {
                "temperature": 0.65,
                "num_ctx": settings.ollama_num_ctx,
            },
        }
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat", json=payload
                )
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            raise OllamaProviderError(f"Local Ollama request failed: {exc}") from exc
        content = (data.get("message") or {}).get("content")
        if not isinstance(content, str) or not content.strip():
            raise OllamaProviderError("Local model returned an empty response")
        result = parse_json_content(content)
        return {
            "provider": "ollama-local",
            "model": self.model,
            "task_type": task_type,
            "status": "generated_for_human_review",
            "summary": result.get("summary", ""),
            "deliverables": result.get("deliverables", {}),
            "decisions": result.get("decisions", []),
            "assumptions": result.get("assumptions", []),
            "risks": result.get("risks", []),
            "next_actions": result.get("next_actions", []),
            "raw_structured_output": result,
            "media_url": None,
        }
