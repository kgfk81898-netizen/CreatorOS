import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from creatoros.models import Base, Project
from creatoros.models_media import Scene, Shot, Character, ReferenceAsset, Location, Prop

@pytest.mark.asyncio
async def test_character_world_and_shot_continuity_records():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)
    async with Session() as session:
        session.add(Project(id="p", title="Feature", target_minutes=90, visual_style="anime"))
        await session.flush()
        character = Character(id="c", project_id="p", name="Mira",
                              canonical_appearance="Short silver hair, amber eyes",
                              wardrobe_rules="Red coat in winter scenes")
        location = Location(id="l", project_id="p", name="Old station",
                            visual_description="Abandoned stone railway station",
                            lighting_rules="Cold blue moonlight")
        prop = Prop(id="pr", project_id="p", name="Silver key",
                    continuity_rules="Remains in Mira's right hand until scene 4")
        session.add_all([character, location, prop])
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
                    character_ids=["c"], reference_asset_ids=["r"], location_id="l",
                    prop_ids=["pr"], continuity_notes="Red coat; silver key in right hand.",
                    shot_type="close_up", framing="close-up", camera_angle="eye_level",
                    camera_movement="slow_dolly_in", lens_mm=50, aspect_ratio="16:9",
                    frame_rate=24, subject_blocking="Mira enters from frame left",
                    action_beats=[{"time": 0, "action": "turns toward camera"}],
                    dialogue="Where is the key?", sound_design="Rain and distant train",
                    lighting_notes="Cold moonlight with warm practical light",
                    start_frame_uri="https://example.com/start.png",
                    end_frame_uri="https://example.com/end.png",
                    keyframe_uris=["https://example.com/mid.png"],
                    transition_in="cut", transition_out="match_cut",
                    edit_notes="Hold on her eyes before cut.")
        session.add(shot)
        await session.commit()
        assert shot.character_ids == ["c"]
        assert shot.reference_asset_ids == ["r"]
        assert shot.location_id == "l"
        assert shot.prop_ids == ["pr"]
        assert shot.camera_movement == "slow_dolly_in"
        assert shot.lens_mm == 50
        assert shot.action_beats[0]["action"] == "turns toward camera"
        assert shot.keyframe_uris == ["https://example.com/mid.png"]
        assert ref.approved is True
    await engine.dispose()

@pytest.mark.asyncio
async def test_all_production_tables_create_successfully():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
