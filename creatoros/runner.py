from sqlalchemy import select
from creatoros.agents import AGENTS
from creatoros.models import ProductionTask, TaskStatus
from creatoros.providers import MockProvider
from creatoros.workflow import refresh_ready_tasks

class WorkflowRunner:
    def __init__(self, provider=None):
        self.provider = provider or MockProvider()

    async def run_one(self, session, task: ProductionTask) -> ProductionTask:
        if task.status not in (TaskStatus.READY.value, TaskStatus.RUNNING.value):
            raise ValueError("Only READY or interrupted RUNNING tasks can be executed")
        role = AGENTS.get(task.agent_role)
        if role is None:
            raise ValueError(f"Unknown agent role: {task.agent_role}")
        task.status = TaskStatus.RUNNING.value
        task.attempts += 1
        task.checkpoint = {"phase": "started", "attempt": task.attempts}
        await session.flush()
        try:
            result = await self.provider.generate(
                task_type=task.key,
                prompt=f"Role: {role.title}. Responsibility: {role.responsibility}. Task: {task.title}",
                options=task.input_data or {},
            )
            task.output_data = result
            task.checkpoint = {"phase": "provider_completed"}
            # Mock output is not creative approval. Keep it in REVIEW until accepted.
            task.status = TaskStatus.REVIEW.value
        except Exception as exc:
            task.status = TaskStatus.FAILED.value
            task.error = str(exc)
            task.checkpoint = {"phase": "failed"}
        await session.flush()
        return task

    async def approve(self, session, task: ProductionTask) -> ProductionTask:
        if task.status != TaskStatus.REVIEW.value:
            raise ValueError("Only REVIEW tasks can be approved")
        task.status = TaskStatus.COMPLETED.value
        task.checkpoint = {**(task.checkpoint or {}), "phase": "approved"}
        await refresh_ready_tasks(session, task.project_id)
        await session.flush()
        return task

    async def next_ready(self, session, project_id: str):
        return await session.scalar(
            select(ProductionTask).where(
                ProductionTask.project_id == project_id,
                ProductionTask.status == TaskStatus.READY.value,
            ).order_by(ProductionTask.updated_at)
        )
