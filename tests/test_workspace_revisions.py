import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.models import Base, Project
from creatoros.models_workspace import WorkspaceRevision

@pytest.mark.asyncio
async def test_workspace_snapshots_are_immutable_project_revisions():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        session.add(Project(id="frozen-melody", title="The Frozen Melody"))
        await session.flush()
        session.add_all([
            WorkspaceRevision(id="rev-1", project_id="frozen-melody", revision=1,
                snapshot={"active_panel": "characters", "selected_character": "layla"},
                note="Initial character design"),
            WorkspaceRevision(id="rev-2", project_id="frozen-melody", revision=2,
                snapshot={"active_panel": "storyboard", "selected_character": "layla"},
                note="Storyboard session"),
        ])
        await session.commit()
        rows = (await session.scalars(select(WorkspaceRevision)
            .where(WorkspaceRevision.project_id == "frozen-melody")
            .order_by(WorkspaceRevision.revision))).all()
        assert [row.revision for row in rows] == [1, 2]
        assert rows[0].snapshot["active_panel"] == "characters"
        assert rows[1].snapshot["active_panel"] == "storyboard"
        assert rows[0].note == "Initial character design"
    await engine.dispose()
