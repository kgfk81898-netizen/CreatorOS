from contextlib import asynccontextmanager
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from uuid import uuid4
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from creatoros.db import SessionLocal, init_db
from creatoros.models import Project, ProductionTask
from creatoros.models_media import Scene, Shot
from creatoros.runner import WorkflowRunner
from creatoros.workflow import create_feature_pipeline
from creatoros.config import settings

runner = WorkflowRunner()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="CreatorOS API", version="0.2.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory="static"), name="static")

@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse("static/index.html")

class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=240)
    brief: str = ""
    format: str = "feature_film"
    target_minutes: int = Field(default=90, ge=1, le=300)
    visual_style: str = "cinematic_3d"

def project_json(p: Project):
    return {"id": p.id, "title": p.title, "brief": p.brief, "format": p.format,
            "target_minutes": p.target_minutes, "visual_style": p.visual_style, "status": p.status}

def task_json(t: ProductionTask):
    return {"id": t.id, "key": t.key, "agent_role": t.agent_role, "title": t.title,
            "status": t.status, "depends_on": t.depends_on, "attempts": t.attempts,
            "checkpoint": t.checkpoint, "output_data": t.output_data, "error": t.error}

@app.get("/health")
async def health():
    return {"status": "ok", "service": "creatoros-api"}

@app.get("/agents")
async def agents():
    from creatoros.agents import AGENTS
    return [{"key": a.key, "title": a.title, "responsibility": a.responsibility} for a in AGENTS.values()]

@app.post("/projects", status_code=201)
async def create_project(payload: ProjectCreate):
    async with SessionLocal() as session:
        project = Project(id=str(uuid4()), **payload.model_dump())
        session.add(project)
        await session.flush()
        tasks = await create_feature_pipeline(session, project)
        await session.commit()
        return {"project": project_json(project), "tasks_created": len(tasks)}

@app.get("/projects")
async def list_projects():
    async with SessionLocal() as session:
        projects = (await session.scalars(select(Project).order_by(Project.created_at.desc()))).all()
        return [project_json(p) for p in projects]

@app.get("/projects/{project_id}")
async def get_project(project_id: str):
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        tasks = (await session.scalars(select(ProductionTask).where(ProductionTask.project_id == project_id))).all()
        return {"project": project_json(project), "tasks": [task_json(t) for t in tasks]}

@app.post("/projects/{project_id}/tasks/{task_id}/run")
async def run_task(project_id: str, task_id: str):
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task or task.project_id != project_id:
            raise HTTPException(404, "Task not found")
        try:
            await runner.run_one(session, task)
            await session.commit()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return task_json(task)

@app.post("/projects/{project_id}/tasks/{task_id}/approve")
async def approve_task(project_id: str, task_id: str):
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task or task.project_id != project_id:
            raise HTTPException(404, "Task not found")
        try:
            await runner.approve(session, task)
            await session.commit()
        except ValueError as exc:
            raise HTTPException(409, str(exc))
        return task_json(task)

@app.post("/projects/{project_id}/run-next")
async def run_next(project_id: str):
    async with SessionLocal() as session:
        project = await session.get(Project, project_id)
        if not project:
            raise HTTPException(404, "Project not found")
        task = await runner.next_ready(session, project_id)
        if not task:
            return {"message": "No ready tasks. Approve pending reviews or inspect failures.", "task": None}
        await runner.run_one(session, task)
        await session.commit()
        return task_json(task)

class SceneCreate(BaseModel):
    number: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=240)
    synopsis: str = ""
    location: str = ""
    time_of_day: str = ""
    target_seconds: int = Field(default=120, ge=1, le=1800)

class ShotCreate(BaseModel):
    number: int = Field(ge=1)
    description: str = Field(min_length=1)
    duration_seconds: int = Field(default=6, ge=1, le=60)
    camera: str = ""
    visual_prompt: str = ""
    continuity_notes: str = ""

@app.post("/projects/{project_id}/scenes", status_code=201)
async def create_scene(project_id: str, payload: SceneCreate):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        scene = Scene(id=str(uuid4()), project_id=project_id, **payload.model_dump())
        session.add(scene)
        await session.commit()
        return {"id": scene.id, **payload.model_dump()}

@app.get("/projects/{project_id}/scenes")
async def list_scenes(project_id: str):
    async with SessionLocal() as session:
        scenes = (await session.scalars(select(Scene).where(Scene.project_id == project_id).order_by(Scene.number))).all()
        return [{"id": s.id, "number": s.number, "title": s.title, "synopsis": s.synopsis,
                 "location": s.location, "time_of_day": s.time_of_day, "target_seconds": s.target_seconds} for s in scenes]

@app.post("/projects/{project_id}/scenes/{scene_id}/shots", status_code=201)
async def create_shot(project_id: str, scene_id: str, payload: ShotCreate):
    async with SessionLocal() as session:
        scene = await session.get(Scene, scene_id)
        if not scene or scene.project_id != project_id:
            raise HTTPException(404, "Scene not found")
        shot = Shot(id=str(uuid4()), scene_id=scene_id, **payload.model_dump())
        session.add(shot)
        await session.commit()
        return {"id": shot.id, **payload.model_dump(), "status": shot.status}

@app.get("/projects/{project_id}/shots")
async def list_shots(project_id: str):
    async with SessionLocal() as session:
        scenes = (await session.scalars(select(Scene).where(Scene.project_id == project_id))).all()
        if not scenes:
            return []
        shots = (await session.scalars(select(Shot).where(Shot.scene_id.in_([s.id for s in scenes])).order_by(Shot.scene_id, Shot.number))).all()
        return [{"id": s.id, "scene_id": s.scene_id, "number": s.number, "description": s.description,
                 "duration_seconds": s.duration_seconds, "camera": s.camera, "status": s.status,
                 "continuity_notes": s.continuity_notes, "asset_url": s.asset_url} for s in shots]

@app.get("/projects/{project_id}/progress")
async def project_progress(project_id: str):
    async with SessionLocal() as session:
        if not await session.get(Project, project_id):
            raise HTTPException(404, "Project not found")
        tasks = (await session.scalars(select(ProductionTask).where(ProductionTask.project_id == project_id))).all()
        scenes = (await session.scalars(select(Scene).where(Scene.project_id == project_id))).all()
        shots = []
        if scenes:
            shots = (await session.scalars(select(Shot).where(Shot.scene_id.in_([s.id for s in scenes])))).all()
        states = ["blocked", "ready", "running", "review", "completed", "failed"]
        return {"project_id": project_id, "task_counts": {state: sum(t.status == state for t in tasks) for state in states},
                "scene_count": len(scenes), "shot_count": len(shots), "shot_seconds_planned": sum(s.duration_seconds for s in shots)}

@app.post("/projects/{project_id}/start-durable")
async def start_durable_workflow(project_id: str):
    try:
        from temporalio.client import Client
        from creatoros.temporal_workflows import FeatureFilmWorkflow
        async with SessionLocal() as session:
            if not await session.get(Project, project_id):
                raise HTTPException(404, "Project not found")
        client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
        handle = await client.start_workflow(
            FeatureFilmWorkflow.run, project_id,
            id="creatoros-film-" + project_id,
            task_queue=settings.temporal_task_queue,
        )
        return {"workflow_id": handle.id, "run_id": handle.result_run_id, "status": "started"}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Temporal is unavailable or workflow already exists: " + str(exc)[:180])

@app.post("/projects/{project_id}/durable-approve/{task_id}")
async def durable_approve(project_id: str, task_id: str):
    try:
        from temporalio.client import Client
        async with SessionLocal() as session:
            task = await session.get(ProductionTask, task_id)
            if not task or task.project_id != project_id:
                raise HTTPException(404, "Task not found")
            if task.status != "review":
                raise HTTPException(409, "Task is not awaiting review")
        client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
        handle = client.get_workflow_handle("creatoros-film-" + project_id)
        await handle.signal("approve_stage", task_id)
        return {"accepted": True, "task_id": task_id}
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(503, "Could not signal durable workflow: " + str(exc)[:180])
