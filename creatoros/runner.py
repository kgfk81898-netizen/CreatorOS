from sqlalchemy import select
from creatoros.agents import AGENTS
from creatoros.models import ProductionTask, TaskStatus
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
            prior_tasks = list((await session.scalars(
                select(ProductionTask)
                .where(
                    ProductionTask.project_id == task.project_id,
                    ProductionTask.id != task.id,
                    ProductionTask.output_data.is_not(None),
                )
                .order_by(ProductionTask.updated_at)
            )).all())
            upstream = []
            for item in prior_tasks[-8:]:
                if item.output_data:
                    upstream.append({
                        "stage": item.key,
                        "agent": item.agent_role,
                        "status": item.status,
                        "output": item.output_data,
                    })
            project_context = task.input_data or {}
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
