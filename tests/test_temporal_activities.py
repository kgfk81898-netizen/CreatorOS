import asyncio

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from creatoros.models import Base, Project, ProductionTask, TaskStatus
import creatoros.temporal_activities as activities


@pytest.mark.asyncio
async def test_parallel_claims_never_return_the_same_ready_task(monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    test_sessions = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(activities, "SessionLocal", test_sessions)

    async with test_sessions() as session:
        session.add(Project(id="claim-project", title="Claim test"))
        session.add_all([
            ProductionTask(
                id=f"task-{index}",
                project_id="claim-project",
                key=f"stage-{index}",
                agent_role="director",
                title=f"Stage {index}",
                status=TaskStatus.READY.value,
                depends_on=[],
                input_data={},
                output_data={},
                checkpoint={},
            )
            for index in range(8)
        ])
        await session.commit()

    first, second = await asyncio.gather(
        activities._claim_ready_tasks("claim-project"),
        activities._claim_ready_tasks("claim-project"),
    )

    assert set(first).isdisjoint(second)
    assert len(first) + len(second) <= 8
    async with test_sessions() as session:
        claimed = list((await session.scalars(
            select(ProductionTask).where(
                ProductionTask.project_id == "claim-project",
                ProductionTask.status == TaskStatus.RUNNING.value,
            )
        )).all())
        assert {task.id for task in claimed} == set(first) | set(second)

    await engine.dispose()
