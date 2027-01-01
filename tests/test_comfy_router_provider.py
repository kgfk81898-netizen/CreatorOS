import pytest

from creatoros.comfy_router_provider import (
    ComfyRouterError,
    _model_path,
    submit_model,
)


def test_model_path_requires_provider_and_model():
    assert _model_path("vendor/model-1") == "https://api.comfy.org/v2/models/vendor/model-1"
    with pytest.raises(ComfyRouterError):
        _model_path("../model")
    with pytest.raises(ComfyRouterError):
        _model_path("model-without-provider")


@pytest.mark.asyncio
async def test_paid_submit_requires_explicit_approval():
    with pytest.raises(ComfyRouterError, match="explicit approval"):
        await submit_model(
            "vendor/model-1",
            {"prompt": "test"},
            approved=False,
            idempotency_key="creatoros-test-key-001",
        )


@pytest.mark.asyncio
async def test_paid_submit_requires_idempotency_key():
    with pytest.raises(ComfyRouterError, match="Idempotency-Key"):
        await submit_model(
            "vendor/model-1",
            {"prompt": "test"},
            approved=True,
            idempotency_key="",
        )
