import pytest

from creatoros.meshy_provider import MeshyError, create_text_to_3d_task, get_meshy_task


@pytest.mark.asyncio
async def test_meshy_generation_requires_explicit_approval():
    with pytest.raises(MeshyError, match="explicit approval"):
        await create_text_to_3d_task(prompt="A game-ready medieval sword", approved=False)


@pytest.mark.asyncio
async def test_meshy_rejects_retired_or_unknown_model(monkeypatch):
    monkeypatch.setenv("CREATOROS_MESHY_API_KEY", "test-key")
    with pytest.raises(MeshyError, match="Unsupported"):
        await create_text_to_3d_task(
            prompt="A stylized oak tree", approved=True, ai_model="meshy-6"
        )


@pytest.mark.asyncio
async def test_meshy_requires_texture_model_for_textured_output(monkeypatch):
    monkeypatch.setenv("CREATOROS_MESHY_API_KEY", "test-key")
    with pytest.raises(MeshyError, match="texture_model"):
        await create_text_to_3d_task(
            prompt="A stylized oak tree", approved=True, should_texture=True, texture_model=None
        )


@pytest.mark.asyncio
async def test_meshy_task_id_is_validated_before_network(monkeypatch):
    monkeypatch.setenv("CREATOROS_MESHY_API_KEY", "test-key")
    with pytest.raises(MeshyError, match="Invalid"):
        await get_meshy_task("../admin")
