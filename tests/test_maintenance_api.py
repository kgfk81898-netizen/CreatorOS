from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from render.public_api.types import UNSET

from creatoros.config import settings
from creatoros.main import (
    OpenHandsDispatchRequest,
    openhands_dispatch,
    openhands_run_status,
)


@pytest.mark.asyncio
async def test_openhands_dispatch_requires_explicit_approval(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "test-creatoros-key")
    monkeypatch.setattr(settings, "render_api_key", "test-render-key")
    monkeypatch.setattr(settings, "render_workflow_slug", "creatoros-maintenance/creatoros_maintenance")

    with pytest.raises(HTTPException) as exc:
        await openhands_dispatch(
            OpenHandsDispatchRequest(
                prompt="Inspect a failing test",
                approved=False,
                request_id="maintenance-123",
                commit_sha="a" * 40,
            ),
            "test-creatoros-key",
        )

    assert exc.value.status_code == 403


@pytest.mark.asyncio
async def test_openhands_dispatch_uses_render_idempotency_key(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "test-creatoros-key")
    monkeypatch.setattr(settings, "render_api_key", "test-render-key")
    monkeypatch.setattr(settings, "render_workflow_slug", "creatoros-maintenance/creatoros_maintenance")
    start_flow = AsyncMock(
        return_value=SimpleNamespace(
            id="frn-abc123456",
            status=SimpleNamespace(value="pending"),
        )
    )

    class FakeRenderAsync:
        def __init__(self, token):
            assert token == "test-render-key"
            self.workflows = SimpleNamespace(start_flow=start_flow)

    monkeypatch.setattr("render.RenderAsync", FakeRenderAsync)

    result = await openhands_dispatch(
        OpenHandsDispatchRequest(
            prompt="Review the provider tests",
            approved=True,
            request_id="maintenance-123",
            commit_sha="a" * 40,
        ),
        "test-creatoros-key",
    )

    assert result == {
        "provider": "render_workflows",
        "status": "pending",
        "run_id": "frn-abc123456",
    }
    start_flow.assert_awaited_once_with(
        "creatoros-maintenance/creatoros_maintenance",
        {"prompt": "Review the provider tests", "approved": True, "commit_sha": "a" * 40, "request_id": "maintenance-123"},
        idempotency_key="maintenance-123",
    )


@pytest.mark.asyncio
async def test_openhands_run_status_returns_terminal_result(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "test-creatoros-key")
    monkeypatch.setattr(settings, "render_api_key", "test-render-key")
    now = datetime.now(UTC)
    get_flow_run = AsyncMock(
        return_value=SimpleNamespace(
            id="frn-abc123456",
            status=SimpleNamespace(value="succeeded"),
            started_at=now,
            completed_at=now,
            results=[{"status": "completed", "result": "Review complete"}],
            error=None,
        )
    )

    class FakeRenderAsync:
        def __init__(self, token):
            self.workflows = SimpleNamespace(get_flow_run=get_flow_run)

    monkeypatch.setattr("render.RenderAsync", FakeRenderAsync)

    result = await openhands_run_status("frn-abc123456", "test-creatoros-key")

    assert result["status"] == "succeeded"
    assert result["result"][0]["result"] == "Review complete"
    get_flow_run.assert_awaited_once_with("frn-abc123456")


@pytest.mark.asyncio
async def test_openhands_run_status_rejects_invalid_run_id(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "test-creatoros-key")

    with pytest.raises(HTTPException) as exc:
        await openhands_run_status("not-a-render-run", "test-creatoros-key")

    assert exc.value.status_code == 422



@pytest.mark.asyncio
async def test_openhands_run_status_normalizes_render_unset_fields(monkeypatch):
    monkeypatch.setattr(settings, "api_key", "test-creatoros-key")
    monkeypatch.setattr(settings, "render_api_key", "test-render-key")
    get_flow_run = AsyncMock(
        return_value=SimpleNamespace(
            id="frn-abc123456",
            status=SimpleNamespace(value="running"),
            started_at=UNSET,
            completed_at=UNSET,
            results=UNSET,
            error=UNSET,
        )
    )

    class FakeRenderAsync:
        def __init__(self, token):
            self.workflows = SimpleNamespace(get_flow_run=get_flow_run)

    monkeypatch.setattr("render.RenderAsync", FakeRenderAsync)

    result = await openhands_run_status("frn-abc123456", "test-creatoros-key")

    assert result == {
        "run_id": "frn-abc123456",
        "status": "running",
        "started_at": None,
        "completed_at": None,
        "result": None,
        "error": None,
    }
