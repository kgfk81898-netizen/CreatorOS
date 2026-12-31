import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.models import Base, Project
from creatoros.models_media import Scene, Shot

@pytest.mark.asyncio
async def test_scene_and_shot_persist():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        project = Project(id="film-1", title="Feature", target_minutes=90, visual_style="anime")
        session.add(project)
        await session.flush()
        scene = Scene(id="scene-1", project_id=project.id, number=1, title="Opening", synopsis="A city wakes.")
        session.add(scene)
        await session.flush()
        shot = Shot(id="shot-1", scene_id=scene.id, number=1, description="Wide establishing shot")
        session.add(shot)
        await session.commit()
        assert shot.status == "planned"
        assert shot.provider_job_id is None
    await engine.dispose()
