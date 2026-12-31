from datetime import timedelta
from temporalio import workflow

@workflow.defn
class FeatureFilmWorkflow:
    def __init__(self):
        self.approved_task_id = None

    @workflow.signal
    async def approve_stage(self, task_id: str):
        self.approved_task_id = task_id

    @workflow.run
    async def run(self, project_id: str) -> dict:
        completed = 0
        while True:
            result = await workflow.execute_activity(
                "creatoros_execute_next_task",
                project_id,
                start_to_close_timeout=timedelta(minutes=45),
                heartbeat_timeout=timedelta(minutes=2),
            )
            if not result.get("task"):
                return {"project_id": project_id, "completed_stages": completed, "status": "waiting_or_complete"}
            task = result["task"]
            if task["status"] == "review":
                task_id = task["id"]
                await workflow.wait_condition(lambda: self.approved_task_id == task_id)
                self.approved_task_id = None
                await workflow.execute_activity(
                    "creatoros_approve_task",
                    task_id,
                    start_to_close_timeout=timedelta(minutes=2),
                )
                completed += 1
            elif task["status"] == "failed":
                raise RuntimeError("Production stage failed: " + task.get("error", "unknown error"))
