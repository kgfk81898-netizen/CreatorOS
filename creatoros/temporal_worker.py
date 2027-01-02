import asyncio
from temporalio.client import Client
from temporalio.worker import Worker
from creatoros.config import settings
from creatoros.db import init_db
import creatoros.models_media  # register scene and shot tables
from creatoros.temporal_activities import execute_next_task, execute_ready_batch, approve_task
from creatoros.temporal_workflows import FeatureFilmWorkflow

async def main():
    await init_db()
    client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
    worker = Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[FeatureFilmWorkflow],
        activities=[execute_next_task, execute_ready_batch, approve_task],
    )
    print("CreatorOS parallel specialist-team worker listening on", settings.temporal_task_queue)
    await worker.run()

if __name__ == "__main__":
    asyncio.run(main())
