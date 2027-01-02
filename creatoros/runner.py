import asyncio
from sqlalchemy import select
from creatoros.agents import AGENTS
from creatoros.models import ProductionTask, Project, TaskStatus
from creatoros.providers import MockProvider
from creatoros.workflow import refresh_ready_tasks


def build_agent_provider():
    """Choose LiteLLM, then local Ollama, otherwise explicit deterministic mock mode."""
    from creatoros.config import settings
    if settings.litellm_base_url.strip() and settings.litellm_model.strip():
        from creatoros.litellm_provider import LiteLLMAgentProvider
        return LiteLLMAgentProvider()
    if settings.ollama_base_url.strip():
        from creatoros.ollama_provider import OllamaAgentProvider
        return OllamaAgentProvider()
    return MockProvider()


class WorkflowRunner:
    def __init__(self, provider=None):
        self.provider = provider if provider is not None else build_agent_provider()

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
            # Pass prior production artifacts to the next specialist. This is the
            # shared project memory that was missing from the original runner.
            # Give each specialist the actual project brief and only its direct,
            # approved dependencies. Avoid arbitrary "last N tasks" context that
            # can omit the critical upstream artifact or leak unrelated drafts.
            project = await session.get(Project, task.project_id)
            project_context = {
                **(task.input_data or {}),
                "project_title": project.title if project else (task.input_data or {}).get("project_title", ""),
                "project_brief": project.brief if project else "",
                "project_format": project.format if project else "",
                "target_minutes": project.target_minutes if project else None,
                "visual_style": project.visual_style if project else "",
            }
            dependency_ids = list(task.depends_on or [])
            prior_tasks = list((await session.scalars(
                select(ProductionTask).where(
                    ProductionTask.project_id == task.project_id,
                    ProductionTask.id.in_(dependency_ids),
                    ProductionTask.status == TaskStatus.COMPLETED.value,
                )
            )).all()) if dependency_ids else []
            upstream = []
            for item in prior_tasks:
                if item.output_data:
                    upstream.append({
                        "stage": item.key,
                        "agent": item.agent_role,
                        "output": item.output_data,
                    })
            prompt = (
                f"Agent role: {role.title} ({role.key}).\n"
                f"Responsibility: {role.responsibility}.\n"
                f"Production stage: {task.key}.\n"
                f"Task: {task.title}.\n"
                f"Project input and brief: {project_context}.\n"
                f"Previous stage artifacts (shared project memory): {upstream}.\n"
                "Create a useful, internally consistent production artifact for this stage. "
                "Be concrete and production-ready. Distinguish facts from assumptions. "
                "Do not claim media has been generated; provide plans, scripts, prompts, "
                "specifications or review findings as appropriate."
            )
            result = await self.provider.generate(
                task_type=task.key,
                prompt=prompt,
                options={**project_context, "upstream_artifacts": upstream},
            )
            task.output_data = result
            provider_name = result.get("provider", "unknown") if isinstance(result, dict) else "unknown"
            task.checkpoint = {
                "phase": "provider_completed",
                "provider": provider_name,
                "upstream_stages_used": [x["stage"] for x in upstream],
            }
            # Generated work is always a draft. Human approval unlocks the next stage.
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


async def run_ready_batch(session_factory, project_id: str, *, max_parallel: int = 3, limit: int = 12):
    """Run the currently-ready specialist tasks concurrently in isolated DB sessions.

    Only the dependency graph can unlock the next wave. Outputs remain in REVIEW;
    this coordinator never approves creative work or launches billable media jobs.
    """
    if not 1 <= max_parallel <= 6:
        raise ValueError("max_parallel must be between 1 and 6")
    if not 1 <= limit <= 30:
        raise ValueError("limit must be between 1 and 30")
    async with session_factory() as session:
        tasks = list((await session.scalars(
            select(ProductionTask)
            .where(
                ProductionTask.project_id == project_id,
                ProductionTask.status == TaskStatus.READY.value,
            )
            .order_by(ProductionTask.updated_at, ProductionTask.key)
            .limit(limit)
        )).all())
        task_ids = [task.id for task in tasks]
    semaphore = asyncio.Semaphore(max_parallel)

    async def execute(task_id: str):
        async with semaphore:
            async with session_factory() as session:
                task = await session.get(ProductionTask, task_id)
                if not task or task.status != TaskStatus.READY.value:
                    return {"task_id": task_id, "status": "skipped"}
                await runner.run_one(session, task)
                await session.commit()
                return {
                    "task_id": task.id,
                    "key": task.key,
                    "agent_role": task.agent_role,
                    "status": task.status,
                    "attempts": task.attempts,
                    "error": task.error,
                }

    results = await asyncio.gather(*(execute(task_id) for task_id in task_ids))
    return {
        "project_id": project_id,
        "dispatched": len(task_ids),
        "completed_wave": sum(1 for item in results if item.get("status") == TaskStatus.REVIEW.value),
        "results": results,
        "human_review_required": True,
        "next_step": "Approve the reviewed deliverables to unlock the next dependency wave.",
    }
