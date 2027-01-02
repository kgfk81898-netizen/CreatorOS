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
        assert len(tasks) == 19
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


@pytest.mark.asyncio
async def test_specialist_departments_fan_out_after_script_review():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        project = Project(id="p3", title="Parallel departments", target_minutes=90, visual_style="cinematic_3d")
        session.add(project)
        tasks = await create_feature_pipeline(session, project)
        by_key = {task.key: task for task in tasks}

        # Simulate the approved upstream story stages.
        for key in ("development", "research", "screenplay"):
            by_key[key].status = TaskStatus.COMPLETED.value
        await refresh_ready_tasks(session, project.id)
        by_key["script_review"].status = TaskStatus.COMPLETED.value
        await refresh_ready_tasks(session, project.id)

        parallel_teams = {
            "visual_bible", "characters", "locations",
            "sound_design", "voice_direction", "music_direction",
        }
        assert all(by_key[key].status == TaskStatus.READY.value for key in parallel_teams)
        assert by_key["shot_planning"].status == TaskStatus.BLOCKED.value
        assert by_key["storyboards"].status == TaskStatus.BLOCKED.value
    await engine.dispose()
