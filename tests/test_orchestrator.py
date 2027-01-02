import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from creatoros.models import Base, Project, ProductionTask, TaskStatus
from creatoros.runner import WorkflowRunner, run_ready_batch


class FakeProvider:
    async def generate(self, *, task_type, prompt, options):
        assert options["project_brief"] == "A film about a lost city"
        return {"provider": "fake", "task_type": task_type, "used": options["upstream_artifacts"]}


@pytest.mark.asyncio
async def test_ready_wave_runs_independent_departments_and_preserves_review_gate(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    import creatoros.runner as runner_module
    monkeypatch.setattr(runner_module, "runner", WorkflowRunner(FakeProvider()))
    async with factory() as session:
        project = Project(id="wave-project", title="Lost City", brief="A film about a lost city")
        session.add(project)
        session.add_all([
            ProductionTask(id="a", project_id=project.id, key="visual_bible", agent_role="art_director",
                           title="Visual bible", status=TaskStatus.READY.value, depends_on=[], input_data={}),
            ProductionTask(id="b", project_id=project.id, key="characters", agent_role="character_designer",
                           title="Character bible", status=TaskStatus.READY.value, depends_on=[], input_data={}),
            ProductionTask(id="c", project_id=project.id, key="shot_planning", agent_role="director",
                           title="Shot plan", status=TaskStatus.BLOCKED.value, depends_on=["a", "b"], input_data={}),
        ])
        await session.commit()

    result = await run_ready_batch(factory, "wave-project", max_parallel=2)
    assert result["dispatched"] == 2
    assert result["completed_wave"] == 2
    assert result["human_review_required"] is True
    async with factory() as session:
        assert (await session.get(ProductionTask, "a")).status == TaskStatus.REVIEW.value
        assert (await session.get(ProductionTask, "b")).status == TaskStatus.REVIEW.value
        assert (await session.get(ProductionTask, "c")).status == TaskStatus.BLOCKED.value
    await engine.dispose()


@pytest.mark.asyncio
async def test_ready_wave_rejects_excessive_parallelism():
    with pytest.raises(ValueError, match="max_parallel"):
        await run_ready_batch(None, "p", max_parallel=99)
