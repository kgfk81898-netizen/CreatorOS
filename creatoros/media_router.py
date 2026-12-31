"""Safe multi-provider media failover orchestration.

Provider-specific adapters are injected by the application. This module deliberately
does not guess vendor request schemas. It only falls back after a definite failure;
an unknown submission outcome is never replayed because that could double-charge.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Iterable


class MediaProviderError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        retryable: bool = True,
        outcome_unknown: bool = False,
        code: str = "provider_error",
    ) -> None:
        super().__init__(message)
        self.retryable = retryable
        self.outcome_unknown = outcome_unknown
        self.code = code


@dataclass(frozen=True)
class MediaProvider:
    name: str
    generate: Callable[..., Awaitable[dict[str, Any]]]
    enabled: bool = True
    supports: Callable[[dict[str, Any]], bool] = lambda _request: True


class AllMediaProvidersFailed(RuntimeError):
    def __init__(self, attempts: list[dict[str, str]]) -> None:
        self.attempts = attempts
        summary = "; ".join(f"{a['provider']}: {a['error']}" for a in attempts)
        super().__init__(f"All eligible media providers failed. {summary}")


class MediaFailoverRouter:
    """Try eligible providers in configured order with strict duplicate-charge guards."""

    def __init__(self, providers: Iterable[MediaProvider]) -> None:
        self.providers = list(providers)

    async def generate(
        self,
        *,
        request: dict[str, Any],
        approved_max_cost_usd: float | None,
    ) -> dict[str, Any]:
        attempts: list[dict[str, str]] = []
        eligible = [
            p for p in self.providers
            if p.enabled and p.supports(request)
        ]
        if not eligible:
            raise AllMediaProvidersFailed([
                {"provider": "router", "error": "no_enabled_compatible_provider"}
            ])

        for provider in eligible:
            # Each provider must independently fit under the user's approved cap.
            estimate = request.get("provider_estimates", {}).get(provider.name)
            if approved_max_cost_usd is not None:
                if estimate is None or float(estimate) > approved_max_cost_usd:
                    attempts.append({
                        "provider": provider.name,
                        "error": "skipped_cost_not_approved",
                    })
                    continue

            try:
                result = await provider.generate(
                    prompt=request["prompt"],
                    options=request.get("options", {}),
                    idempotency_key=request.get("idempotency_key"),
                    max_cost_usd=approved_max_cost_usd,
                )
                if not isinstance(result, dict) or not result.get("media_url"):
                    raise MediaProviderError(
                        "Provider returned no verified media URL",
                        retryable=True,
                        code="empty_media_result",
                    )
                return {
                    **result,
                    "provider": provider.name,
                    "router": {
                        "status": "generated",
                        "attempted_providers": [a["provider"] for a in attempts]
                        + [provider.name],
                        "fallback_used": bool(attempts),
                    },
                }
            except MediaProviderError as exc:
                attempts.append({
                    "provider": provider.name,
                    "error": f"{exc.code}: {exc}",
                })
                # If the provider may have accepted the job, never submit elsewhere:
                # the first job could still complete and be billed.
                if exc.outcome_unknown or not exc.retryable:
                    raise AllMediaProvidersFailed(attempts) from exc
            except (TimeoutError, ConnectionError) as exc:
                # A generic network timeout is ambiguous: acceptance may have happened.
                attempts.append({
                    "provider": provider.name,
                    "error": f"submission_outcome_unknown: {exc}",
                })
                raise AllMediaProvidersFailed(attempts) from exc

        raise AllMediaProvidersFailed(attempts)
