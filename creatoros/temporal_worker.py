import asyncio
from temporalio.client import Client
from temporalio.worker import Worker
from creatoros.config import settings
from creatoros.temporal_activities import execute_next_task, approve_task
from creatoros.temporal_workflows import FeatureFilmWorkflow

async def main():
    client = await Client.connect(settings.temporal_address, namespace=settings.temporal_namespace)
    worker = Worker(
        client,
        task_queue=settings.temporal_task_queue,
        workflows=[FeatureFilmWorkflow],
        activities=[execute_next_task, approve_task],
    )
    print("CreatorOS durable worker listening on", settings.temporal_task_queue)
    await worker.run()

if __name__ == "__main__":
    asyncio.run(main())
