import asyncio
from temporalio import activity
from sqlalchemy import select, update
from creatoros.db import SessionLocal
from creatoros.models import Project, ProjectStatus, ProductionTask, TaskStatus
from creatoros.runner import WorkflowRunner

runner = WorkflowRunner()
MAX_PARALLEL_TEAM_TASKS = 6


async def _claim_ready_tasks(project_id: str) -> list[str]:
    """Atomically claim READY rows so overlapping workers cannot run one task twice."""
    async with SessionLocal() as session:
        candidate_ids = list((await session.scalars(
            select(ProductionTask.id)
            .where(
                ProductionTask.project_id == project_id,
                ProductionTask.status == TaskStatus.READY.value,
            )
            .order_by(ProductionTask.updated_at)
            .limit(MAX_PARALLEL_TEAM_TASKS)
        )).all())

        claimed_ids = []
        for task_id in candidate_ids:
            claimed_id = await session.scalar(
                update(ProductionTask)
                .where(
                    ProductionTask.id == task_id,
                    ProductionTask.project_id == project_id,
                    ProductionTask.status == TaskStatus.READY.value,
                )
                .values(
                    status=TaskStatus.RUNNING.value,
                    checkpoint={"phase": "claimed_for_parallel_team_execution"},
                )
                .returning(ProductionTask.id)
            )
            if claimed_id:
                claimed_ids.append(claimed_id)
        await session.commit()
        return claimed_ids


async def _execute_claimed_task(task_id: str) -> dict:
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task:
            return {"id": task_id, "status": "failed", "error": "Task disappeared after claim"}
        await activity.heartbeat({"task_id": task_id, "stage": task.key})
        await runner.run_one(session, task)
        result = {
            "id": task.id,
            "key": task.key,
            "status": task.status,
            "error": task.error,
        }
        await session.commit()
        return result


async def _record_unexpected_failure(task_id: str, error: Exception) -> dict:
    """Release a claimed task from RUNNING if its execution crashed outside runner handling."""
    message = f"{type(error).__name__}: {error}"[:4000]
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if task and task.status == TaskStatus.RUNNING.value:
            task.status = TaskStatus.FAILED.value
            task.error = message
            task.checkpoint = {"phase": "activity_failed"}
            await session.commit()
            return {"id": task_id, "key": task.key, "status": "failed", "error": message}
        if task:
            return {
                "id": task_id,
                "key": task.key,
                "status": task.status,
                "error": task.error,
            }
    return {"id": task_id, "status": "failed", "error": "Task disappeared after claim"}


async def _project_summary(project_id: str) -> dict:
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
        return {
            "tasks": [],
            "task_counts": counts,
            "is_complete": is_complete,
            "has_failures": has_failures,
        }


@activity.defn(name="creatoros_execute_ready_batch")
async def execute_ready_batch(project_id: str) -> dict:
    """Claim and execute independent READY specialist-team tasks concurrently."""
    task_ids = await _claim_ready_tasks(project_id)
    if not task_ids:
        return await _project_summary(project_id)

    outcomes = await asyncio.gather(
        *(_execute_claimed_task(task_id) for task_id in task_ids),
        return_exceptions=True,
    )
    results = []
    for task_id, outcome in zip(task_ids, outcomes):
        if isinstance(outcome, asyncio.CancelledError):
            raise outcome
        if isinstance(outcome, Exception):
            try:
                results.append(await _record_unexpected_failure(task_id, outcome))
            except Exception as recovery_error:
                # Preserve the original failure context; Temporal can retry the
                # activity, and the task remains visibly RUNNING for diagnosis.
                results.append({
                    "id": task_id,
                    "status": "failed",
                    "error": (
                        f"Execution failed ({type(outcome).__name__}); "
                        f"failure recording also failed ({type(recovery_error).__name__})"
                    ),
                })
        else:
            results.append(outcome)
    return {"tasks": results}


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
        return {
            "task": None,
            "task_counts": counts,
            "is_complete": is_complete,
            "has_failures": has_failures,
        }


@activity.defn(name="creatoros_approve_task")
async def approve_task(task_id: str) -> dict:
    async with SessionLocal() as session:
        task = await session.get(ProductionTask, task_id)
        if not task:
            raise ValueError("Task not found")
        await runner.approve(session, task)
        await session.commit()
        return {"task_id": task_id, "status": task.status}
