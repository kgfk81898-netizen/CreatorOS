import pytest
from creatoros.agents import AGENTS
from creatoros.models import Project, TaskStatus
from creatoros.workflow import create_feature_pipeline, refresh_ready_tasks
from creatoros.runner import WorkflowRunner
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.models import Base

@pytest.mark.asyncio
async def test_feature_pipeline_is_dependency_ordered():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        project = Project(id="p1", title="Test feature", target_minutes=90, visual_style="anime")
        session.add(project)
        tasks = await create_feature_pipeline(session, project)
        assert len(tasks) == 16
        assert tasks[0].status == TaskStatus.READY.value
        assert all(t.status == TaskStatus.BLOCKED.value for t in tasks[1:])
        assert set(t.agent_role for t in tasks).issubset(AGENTS)
    await engine.dispose()

@pytest.mark.asyncio
async def test_task_requires_review_before_next_stage():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        project = Project(id="p2", title="Test feature", target_minutes=90, visual_style="cinematic_3d")
        session.add(project)
        tasks = await create_feature_pipeline(session, project)
        runner = WorkflowRunner()
        await runner.run_one(session, tasks[0])
        assert tasks[0].status == TaskStatus.REVIEW.value
        assert tasks[1].status == TaskStatus.BLOCKED.value
        await runner.approve(session, tasks[0])
        assert tasks[1].status == TaskStatus.READY.value
    await engine.dispose()
