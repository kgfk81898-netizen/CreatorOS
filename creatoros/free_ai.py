"""Free-tier text inference with explicit provider failover.

Only providers with user-supplied credentials are activated. No paid fallback is
configured: OpenRouter uses its free-only router, and all other endpoints are
fixed to their vendors' public API hosts.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

import httpx


@dataclass(frozen=True)
class Provider:
    id: str
    base_url: str
    api_key: str
    model: str
    extra_headers: dict[str, str]


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def configured_providers() -> list[Provider]:
    """Return configured providers in operator-selected priority order."""
    cloudflare_account = _env("CREATOROS_CLOUDFLARE_ACCOUNT_ID")
    cloudflare_token = _env("CREATOROS_CLOUDFLARE_API_TOKEN")
    candidates = {
        "cloudflare": Provider(
            "cloudflare",
            f"https://api.cloudflare.com/client/v4/accounts/{cloudflare_account}/ai/v1",
            cloudflare_token,
            _env("CREATOROS_CLOUDFLARE_MODEL", "@cf/meta/llama-3.3-70b-instruct-fp8-fast"),
            {},
        ),
        "gemini": Provider(
            "gemini",
            "https://generativelanguage.googleapis.com/v1beta/openai",
            _env("CREATOROS_GEMINI_API_KEY"),
            _env("CREATOROS_GEMINI_MODEL", "gemini-2.5-flash"),
            {},
        ),
        "groq": Provider(
            "groq",
            "https://api.groq.com/openai/v1",
            _env("CREATOROS_GROQ_API_KEY"),
            _env("CREATOROS_GROQ_MODEL", "openai/gpt-oss-120b"),
            {},
        ),
        "cohere": Provider(
            "cohere",
            "https://api.cohere.ai/compatibility/v1",
            _env("CREATOROS_COHERE_API_KEY"),
            _env("CREATOROS_COHERE_MODEL", "command-a-plus-05-2026"),
            {},
        ),
        "nvidia": Provider(
            "nvidia",
            "https://integrate.api.nvidia.com/v1",
            _env("CREATOROS_NVIDIA_API_KEY"),
            _env("CREATOROS_NVIDIA_MODEL", "nvidia/nemotron-3.5-super-vl-120b-a12b"),
            {},
        ),
        "openrouter": Provider(
            "openrouter",
            "https://openrouter.ai/api/v1",
            _env("CREATOROS_OPENROUTER_API_KEY"),
            _env("CREATOROS_OPENROUTER_MODEL", "openrouter/free"),
            {"HTTP-Referer": "https://creatoros-bmw1.onrender.com", "X-Title": "CreatorOS"},
        ),
    }
    order = [item.strip().lower() for item in _env(
        "CREATOROS_FREE_AI_PROVIDER_ORDER", "cloudflare,gemini,groq,cohere,nvidia,openrouter"
    ).split(",") if item.strip()]
    result: list[Provider] = []
    for provider_id in order:
        provider = candidates.get(provider_id)
        if not provider or not provider.api_key or (provider_id == "cloudflare" and not cloudflare_account):
            continue
        result.append(provider)
    return result


def provider_status() -> list[dict[str, Any]]:
    configured = {item.id for item in configured_providers()}
    descriptions = {
        "cloudflare": "Cloudflare Workers AI · 10,000 neurons/day on Workers Free",
        "gemini": "Google Gemini API · free-tier model quotas vary by account and model",
        "groq": "Groq Cloud · free-plan model-specific rate limits",
        "cohere": "Cohere Trial API · 1,000 calls/month; Chat endpoint 20 RPM",
        "openrouter": "OpenRouter Free Models Router · free models only; availability and quotas vary",
        "nvidia": "NVIDIA NIM · free serverless endpoints for development; model availability and rate limits vary",
    }
    return [
        {"id": provider_id, "name": descriptions[provider_id], "configured": provider_id in configured,
         "status": "ready" if provider_id in configured else "needs_credentials"}
        for provider_id in ("cloudflare", "gemini", "groq", "cohere", "nvidia", "openrouter")
    ]


async def generate_text(prompt: str, system: str = "", max_tokens: int = 1600) -> dict[str, Any]:
    providers = configured_providers()
    if not providers:
        raise RuntimeError("No free AI provider is configured. Add at least one provider key in CreatorOS environment variables.")
    messages = []
    if system.strip():
        messages.append({"role": "system", "content": system.strip()[:4000]})
    messages.append({"role": "user", "content": prompt.strip()})
    failures: list[str] = []
    async with httpx.AsyncClient(timeout=httpx.Timeout(55.0, connect=10.0), follow_redirects=False) as client:
        for provider in providers:
            headers = {"Authorization": f"Bearer {provider.api_key}", "Content-Type": "application/json"}
            headers.update(provider.extra_headers)
            payload = {
                "model": provider.model,
                "messages": messages,
                "temperature": 0.4,
                "max_tokens": max(64, min(int(max_tokens), 3000)),
            }
            try:
                response = await client.post(provider.base_url + "/chat/completions", headers=headers, json=payload)
                if response.status_code >= 400:
                    failures.append(f"{provider.id}:HTTP_{response.status_code}")
                    continue
                data = response.json()
                choices = data.get("choices") if isinstance(data, dict) else None
                message = choices[0].get("message", {}) if choices and isinstance(choices[0], dict) else {}
                answer = message.get("content") if isinstance(message, dict) else None
                if isinstance(answer, list):
                    answer = "".join(part.get("text", "") for part in answer if isinstance(part, dict))
                if not isinstance(answer, str) or not answer.strip():
                    failures.append(f"{provider.id}:empty_response")
                    continue
                return {
                    "ok": True,
                    "provider": provider.id,
                    "model": data.get("model", provider.model),
                    "content": answer.strip(),
                    "fallback_attempts": failures,
                }
            except (httpx.HTTPError, ValueError, KeyError, TypeError):
                failures.append(f"{provider.id}:connection_or_response_error")
    raise RuntimeError("All configured free AI providers failed: " + ", ".join(failures))
