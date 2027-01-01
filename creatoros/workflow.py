from uuid import uuid4
from sqlalchemy import select
from creatoros.models import Project, ProductionTask, ProjectStatus, TaskStatus

# Independent specialist departments branch after the screenplay review.
# The dependency graph synchronizes their shared outputs only when a downstream
# deliverable genuinely needs them; it does not serialize unrelated departments.
PIPELINE = [
    ("development", "showrunner", "Creative brief and production plan", []),
    ("research", "researcher", "Research and reference pack", ["development"]),
    ("screenplay", "screenwriter", "Feature screenplay draft", ["research"]),
    ("script_review", "story_editor", "Screenplay structure and dialogue review", ["screenplay"]),
    ("visual_bible", "art_director", "Visual style bible and art direction", ["script_review"]),
    ("characters", "character_designer", "Canonical character bible and visual references", ["script_review"]),
    ("locations", "environment_designer", "Locations, environments, props and spatial bible", ["script_review"]),
    ("sound_design", "sound_designer", "Dialogue sound, ambience, Foley and effects plan", ["script_review"]),
    ("voice_direction", "voice_director", "Character voice profiles and performance direction", ["script_review"]),
    ("music_direction", "composer", "Musical themes, motifs and score direction", ["script_review"]),
    ("shot_planning", "director", "Scene breakdown and shot plan", ["characters", "locations"]),
    ("storyboards", "storyboard_artist", "Storyboard and shot continuity", ["shot_planning", "visual_bible"]),
    ("animation_plan", "animation_director", "Animation and performance plan", ["storyboards", "characters"]),
    ("production_schedule", "production_coordinator", "Integrated production schedule and budget", ["animation_plan", "sound_design", "voice_direction", "music_direction"]),
    ("shot_production", "director", "Generate and review shots", ["production_schedule"]),
    ("continuity_review", "continuity_supervisor", "Film-wide visual, audio and narrative continuity review", ["shot_production"]),
    ("edit", "editor", "Assemble picture, dialogue, music and effects", ["continuity_review"]),
    ("final_qa", "qa_critic", "Final technical and creative quality review", ["edit"]),
    ("delivery", "publisher", "Prepare master and delivery package", ["final_qa"]),
]

async def create_feature_pipeline(session, project: Project) -> list[ProductionTask]:
    tasks = []
    ids = {key: str(uuid4()) for key, *_ in PIPELINE}
    for key, role, title, dependencies in PIPELINE:
        task = ProductionTask(
            id=ids[key], project_id=project.id, key=key, agent_role=role,
            title=title, status=TaskStatus.READY.value if not dependencies else TaskStatus.BLOCKED.value,
            depends_on=[ids[d] for d in dependencies], input_data={"project_title": project.title},
        )
        session.add(task)
        tasks.append(task)
    project.status = ProjectStatus.RUNNING.value
    await session.flush()
    return tasks

async def refresh_ready_tasks(session, project_id: str) -> int:
    tasks = list((await session.scalars(select(ProductionTask).where(ProductionTask.project_id == project_id))).all())
    completed = {t.id for t in tasks if t.status == TaskStatus.COMPLETED.value}
    count = 0
    for task in tasks:
        if task.status == TaskStatus.BLOCKED.value and all(dep in completed for dep in (task.depends_on or [])):
            task.status = TaskStatus.READY.value
            count += 1
    await session.flush()
    return count
