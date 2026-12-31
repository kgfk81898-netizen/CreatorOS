import json
import pytest

from creatoros.comfyui_provider import ComfyUIError, get_workflow_history, submit_workflow


@pytest.mark.asyncio
async def test_comfyui_requires_approval(monkeypatch):
    monkeypatch.setenv("CREATOROS_COMFYUI_BASE_URL", "http://127.0.0.1:8188")
    with pytest.raises(ComfyUIError, match="approval"):
        await submit_workflow({"1": {"class_type": "EmptyLatentImage"}}, approved=False)


@pytest.mark.asyncio
async def test_comfyui_rejects_remote_http(monkeypatch):
    monkeypatch.setenv("CREATOROS_COMFYUI_BASE_URL", "http://example.com:8188")
    with pytest.raises(ComfyUIError, match="HTTPS"):
        await get_workflow_history("abc123")


@pytest.mark.asyncio
async def test_comfyui_rejects_bad_prompt_id_before_network(monkeypatch):
    monkeypatch.setenv("CREATOROS_COMFYUI_BASE_URL", "http://127.0.0.1:8188")
    with pytest.raises(ComfyUIError, match="Invalid"):
        await get_workflow_history("../admin")


@pytest.mark.asyncio
async def test_comfyui_requires_configured_server(monkeypatch):
    monkeypatch.delenv("CREATOROS_COMFYUI_BASE_URL", raising=False)
    with pytest.raises(ComfyUIError, match="not configured"):
        await get_workflow_history("abc123")
