from datetime import timedelta
from temporalio import workflow

@workflow.defn
class FeatureFilmWorkflow:
    def __init__(self):
        self.approved_task_ids = set()
        self.wake_requested = False

    @workflow.signal
    async def approve_stage(self, task_id: str):
        self.approved_task_ids.add(task_id)

    @workflow.signal
    async def wake(self):
        self.wake_requested = True

    @workflow.run
    async def run(self, project_id: str) -> dict:
        completed = 0
        while True:
            result = await workflow.execute_activity(
                "creatoros_execute_ready_batch",
                project_id,
                start_to_close_timeout=timedelta(minutes=90),
                heartbeat_timeout=timedelta(minutes=2),
            )
            batch = result.get("tasks", [])
            if not batch:
                if result.get("has_failures"):
                    raise RuntimeError("One or more production team tasks failed")
                if result.get("is_complete"):
                    return {"project_id": project_id, "completed_tasks": completed, "status": "completed"}
                self.wake_requested = False
                await workflow.wait_condition(lambda: self.wake_requested, timeout=timedelta(seconds=30))
                continue

            failures = [task for task in batch if task["status"] == "failed"]
            if failures:
                names = ", ".join(task.get("key", task["id"]) for task in failures)
                raise RuntimeError("Production team task(s) failed: " + names)

            # All tasks in this batch have already run concurrently. Preserve
            # individual human review gates before releasing dependent teams.
            for task in batch:
                if task["status"] != "review":
                    continue
                task_id = task["id"]
                await workflow.wait_condition(lambda task_id=task_id: task_id in self.approved_task_ids)
                self.approved_task_ids.remove(task_id)
                await workflow.execute_activity(
                    "creatoros_approve_task",
                    task_id,
                    start_to_close_timeout=timedelta(minutes=2),
                )
                completed += 1
