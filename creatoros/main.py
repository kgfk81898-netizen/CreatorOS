from contextlib import asynccontextmanager
from uuid import uuid4
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from creatoros.db import SessionLocal, init_db
from creatoros.models import Project, ProductionTask
from creatoros.runner import WorkflowRunner
from creatoros.workflow import create_feature_pipeline

runner = WorkflowRunner()

@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    yield

app = FastAPI(title="CreatorOS API", version="0.1.0", lifespan=lifespan)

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
