import asyncio
from temporalio import activity
from sqlalchemy import select
from creatoros.db import SessionLocal
from creatoros.models import Project, ProjectStatus, ProductionTask, TaskStatus
from creatoros.runner import WorkflowRunner

runner = WorkflowRunner()
MAX_PARALLEL_TEAM_TASKS = 6

@activity.defn(name="creatoros_execute_ready_batch")
async def execute_ready_batch(project_id: str) -> dict:
    """Claim and execute independent READY specialist-team tasks concurrently."""
    async with SessionLocal() as session:
        ready = list((await session.scalars(
            select(ProductionTask)
            .where(
                ProductionTask.project_id == project_id,
                ProductionTask.status == TaskStatus.READY.value,
            )
            .order_by(ProductionTask.updated_at)
            .limit(MAX_PARALLEL_TEAM_TASKS)
        )).all())
        task_ids = [task.id for task in ready]
        # Claim the batch before releasing the transaction so a second worker
        # cannot pick the same tasks after this transaction commits.
        for task in ready:
            task.status = TaskStatus.RUNNING.value
            task.checkpoint = {"phase": "claimed_for_parallel_team_execution"}
        await session.commit()

    async def execute_one(task_id: str) -> dict:
        async with SessionLocal() as session:
            task = await session.get(ProductionTask, task_id)
            if not task:
                return {"id": task_id, "status": "failed", "error": "Task disappeared after claim"}
            await activity.heartbeat({"task_id": task_id, "stage": task.key})
            await runner.run_one(session, task)
            result = {"id": task.id, "key": task.key, "status": task.status, "error": task.error}
            await session.commit()
            return result

    if task_ids:
        results = await asyncio.gather(*(execute_one(task_id) for task_id in task_ids))
        return {"tasks": results}

    async with SessionLocal() as session:
        tasks = list((await session.scalars(
            select(ProductionTask).where(ProductionTask.project_id == project_id)
        )).all())
        counts = {state.value: sum(t.status == state.value for t in tasks) for state in TaskStatus}
        is_complete = bool(tasks) and counts[TaskStatus.COMPLETED.value] == len(tasks)
        has_failures = counts[TaskStatus.FAILED.value] > 0
        project = await session.get(Project, project_id)
        if project and is_complete:
            project.status = ProjectStatus.COMPLETED.value
        elif project and has_failures:
            project.status = ProjectStatus.FAILED.value
        await session.commit()
        return {"tasks": [], "task_counts": counts, "is_complete": is_complete, "has_failures": has_failures}

@activity.defn(name="creatoros_execute_next_task")
async def execute_next_task(project_id: str) -> dict:
    # Backward-compatible single-task activity for existing workflow histories.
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
