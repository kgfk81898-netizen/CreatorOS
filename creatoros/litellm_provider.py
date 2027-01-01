"""OpenAI-compatible LiteLLM gateway provider for specialist agents.

LiteLLM is optional and self-hosted/externally operated. CreatorOS sends one
OpenAI-compatible chat-completions request to the configured gateway.
"""
from __future__ import annotations

from typing import Any

import httpx

from creatoros.config import settings
from creatoros.ollama_provider import parse_json_content


class LiteLLMProviderError(RuntimeError):
    pass


class LiteLLMAgentProvider:
    def __init__(self) -> None:
        if not settings.litellm_base_url.strip() or not settings.litellm_model.strip():
            raise LiteLLMProviderError(
                "Set CREATOROS_LITELLM_BASE_URL and CREATOROS_LITELLM_MODEL"
            )
        self.base_url = settings.litellm_base_url.rstrip("/")
        self.default_model = settings.litellm_model.strip()
        self.api_key = settings.litellm_api_key.strip()
        self.timeout = httpx.Timeout(settings.litellm_timeout_seconds, connect=15)

    def _model_for_task(self, task_type: str) -> str:
        task = task_type.lower()
        if task in {"research"}:
            return settings.litellm_model_research.strip() or self.default_model
        if task in {"screenplay", "script_review"}:
            return settings.litellm_model_writing.strip() or self.default_model
        if task in {"visual_bible", "characters"}:
            return settings.litellm_model_visual.strip() or settings.litellm_model_creative.strip() or self.default_model
        if task in {"locations"}:
            return settings.litellm_model_environment.strip() or settings.litellm_model_creative.strip() or self.default_model
        if task in {"animation_plan", "shot_planning", "storyboards", "shot_production"}:
            return settings.litellm_model_animation.strip() or settings.litellm_model_creative.strip() or self.default_model
        if task in {"sound_design", "voice_direction", "music_direction"}:
            return settings.litellm_model_audio.strip() or self.default_model
        if task in {"production_schedule", "development"}:
            return settings.litellm_model_planning.strip() or self.default_model
        if task in {"continuity_review", "final_qa"}:
            return settings.litellm_model_review.strip() or self.default_model
        return self.default_model

    def _endpoint(self) -> str:
        if self.base_url.endswith("/v1"):
            return f"{self.base_url}/chat/completions"
        return f"{self.base_url}/v1/chat/completions"

    async def generate(
        self, *, task_type: str, prompt: str, options: dict[str, Any]
    ) -> dict[str, Any]:
        system = (
            "You are a specialist member of a professional film production team. "
            "Return one valid JSON object only with keys summary, deliverables, "
            "decisions, assumptions, risks, next_actions. Do not claim that media "
            "has been generated unless a media tool actually generated it. "
            "Label assumptions and write in Arabic unless English is requested."
        )
        model = self._model_for_task(task_type)
        payload = {
            "model": model,
            "temperature": 0.65,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        headers = {"Accept": "application/json", "Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.post(self._endpoint(), json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
        except httpx.TimeoutException as exc:
            raise LiteLLMProviderError("LiteLLM gateway request timed out") from exc
        except httpx.HTTPStatusError as exc:
            raise LiteLLMProviderError(
                f"LiteLLM gateway returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise LiteLLMProviderError("LiteLLM gateway network or response error") from exc

        choices = data.get("choices") or []
        message = choices[0].get("message", {}) if choices else {}
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise LiteLLMProviderError("LiteLLM gateway returned empty assistant content")
        try:
            result = parse_json_content(content)
        except RuntimeError as exc:
            raise LiteLLMProviderError(str(exc)) from exc
        usage = data.get("usage") or {}
        return {
            "provider": "litellm-gateway",
            "model": model,
            "task_type": task_type,
            "status": "generated_for_human_review",
            "summary": result.get("summary", ""),
            "deliverables": result.get("deliverables", {}),
            "decisions": result.get("decisions", []),
            "assumptions": result.get("assumptions", []),
            "risks": result.get("risks", []),
            "next_actions": result.get("next_actions", []),
            "raw_structured_output": result,
            "usage": {
                "prompt_tokens": usage.get("prompt_tokens"),
                "completion_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens"),
            },
            "media_url": None,
        }
