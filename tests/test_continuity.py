import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.models import Base, Project
from creatoros.models_media import Scene, Shot, Character, ReferenceAsset

@pytest.mark.asyncio
async def test_character_reference_and_shot_continuity_records():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        project = Project(id="p", title="Feature", target_minutes=90, visual_style="anime")
        session.add(project)
        await session.flush()
        character = Character(id="c", project_id="p", name="Mira",
                              canonical_appearance="Short silver hair, amber eyes")
        session.add(character)
        await session.flush()
        ref = ReferenceAsset(id="r", project_id="p", character_id="c",
                             kind="character_image", label="Front view",
                             uri="https://example.com/mira.png", view_angle="front", approved=True)
        session.add(ref)
        await session.flush()
        scene = Scene(id="s", project_id="p", number=1, title="Opening")
        session.add(scene)
        await session.flush()
        shot = Shot(id="sh", scene_id="s", number=1, description="Mira enters",
                    character_ids=["c"], reference_asset_ids=["r"],
                    continuity_notes="Silver hair and amber eyes remain unchanged.")
        session.add(shot)
        await session.commit()
        assert shot.character_ids == ["c"]
        assert shot.reference_asset_ids == ["r"]
        assert ref.approved is True
    await engine.dispose()

@pytest.mark.asyncio
async def test_models_create_all_with_continuity_tables():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
