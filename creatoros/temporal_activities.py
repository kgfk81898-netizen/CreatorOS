from temporalio import activity
from sqlalchemy import select
from creatoros.db import SessionLocal
from creatoros.models import Project, ProjectStatus, ProductionTask, TaskStatus
from creatoros.runner import WorkflowRunner

runner = WorkflowRunner()

@activity.defn(name="creatoros_execute_next_task")
async def execute_next_task(project_id: str) -> dict:
    async with SessionLocal() as session:
        task = await runner.next_ready(session, project_id)
        if task:
            await activity.heartbeat({"task_id": task.id, "stage": task.key})
            await runner.run_one(session, task)
            result = {"id": task.id, "key": task.key, "status": task.status, "error": task.error}
            await session.commit()
            return {"task": result}
        tasks = list((await session.scalars(select(ProductionTask).where(ProductionTask.project_id == project_id))).all())
        counts = {state.value: sum(t.status == state.value for t in tasks) for state in TaskStatus}
        is_complete = bool(tasks) and counts[TaskStatus.COMPLETED.value] == len(tasks)
        has_failures = counts[TaskStatus.FAILED.value] > 0
        project = await session.get(Project, project_id)
        if project and is_complete:
            project.status = ProjectStatus.COMPLETED.value
        elif project and has_failures:
            project.status = ProjectStatus.FAILED.value
        await session.commit()
        return {"task": None, "task_counts": counts, "is_complete": is_complete, "has_failures": has_failures}

@activity.defn(name="creatoros_approve_task")
async def approve_task(task_id: str) -> dict:
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task:
            raise ValueError("Task not found")
        await runner.approve(session, task)
        await session.commit()
        return {"task_id": task_id, "status": task.status}
