import pytest

from creatoros.media_router import (
    AllMediaProvidersFailed,
    MediaFailoverRouter,
    MediaProvider,
    MediaProviderError,
)


@pytest.mark.asyncio
async def test_falls_back_after_definite_provider_failure():
    calls = []

    async def unavailable(**kwargs):
        calls.append("primary")
        raise MediaProviderError("quota exhausted", retryable=True, code="quota")

    async def backup(**kwargs):
        calls.append("backup")
        return {"media_url": "https://cdn.example/clip.mp4", "status": "completed"}

    router = MediaFailoverRouter([
        MediaProvider("primary", unavailable),
        MediaProvider("backup", backup),
    ])
    result = await router.generate(
        request={"prompt": "cinematic shot", "idempotency_key": "shot-001"},
        approved_max_cost_usd=None,
    )
    assert calls == ["primary", "backup"]
    assert result["provider"] == "backup"
    assert result["router"]["fallback_used"] is True


@pytest.mark.asyncio
async def test_does_not_fallback_when_submission_outcome_is_unknown():
    calls = []

    async def uncertain(**kwargs):
        calls.append("primary")
        raise MediaProviderError(
            "timeout after submit", retryable=True, outcome_unknown=True
        )

    async def backup(**kwargs):
        calls.append("backup")
        return {"media_url": "https://cdn.example/clip.mp4"}

    router = MediaFailoverRouter([
        MediaProvider("primary", uncertain),
        MediaProvider("backup", backup),
    ])
    with pytest.raises(AllMediaProvidersFailed):
        await router.generate(
            request={"prompt": "shot"},
            approved_max_cost_usd=None,
        )
    assert calls == ["primary"]


@pytest.mark.asyncio
async def test_cost_cap_skips_unapproved_provider():
    calls = []

    async def provider(**kwargs):
        calls.append(True)
        return {"media_url": "https://cdn.example/clip.mp4"}

    router = MediaFailoverRouter([MediaProvider("paid", provider)])
    with pytest.raises(AllMediaProvidersFailed):
        await router.generate(
            request={
                "prompt": "shot",
                "provider_estimates": {"paid": 0.80},
            },
            approved_max_cost_usd=0.25,
        )
    assert calls == []
