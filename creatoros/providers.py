from typing import Any, Protocol

class GenerationProvider(Protocol):
    async def generate(self, *, task_type: str, prompt: str, options: dict[str, Any]) -> dict[str, Any]: ...

class MockProvider:
    """Deterministic development provider. It creates metadata, not actual media."""
    async def generate(self, *, task_type: str, prompt: str, options: dict[str, Any]) -> dict[str, Any]:
        return {
            "provider": "mock",
            "task_type": task_type,
            "status": "simulated",
            "prompt_preview": prompt[:500],
            "options": options,
            "media_url": None,
            "note": "Connect a real provider adapter to generate media.",
        }
