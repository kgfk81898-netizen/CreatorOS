# Durable production workers

The API and Temporal worker are separate processes. The API starts a long-lived feature-film workflow; the worker executes database-backed production stages. A stage result enters REVIEW and the workflow waits for a human approval signal before unlocking the next stage. Temporal persists workflow history so the workflow can recover after worker restarts.

## Configuration
Set CREATOROS_TEMPORAL_ADDRESS, CREATOROS_TEMPORAL_NAMESPACE and CREATOROS_TEMPORAL_TASK_QUEUE. Start a Temporal service separately, then run:

```bash
pip install -r requirements.txt
uvicorn creatoros.main:app --host 0.0.0.0 --port 8000
python -m creatoros.temporal_worker
```

Create a project through the dashboard or POST /projects, then POST /projects/{id}/start-durable. Approve each review stage with POST /projects/{id}/durable-approve/{task_id}.

## Important current limitation
This durable workflow currently orchestrates the initial planning-stage tasks through the mock provider. It does not yet create media. The Fal adapter is a provider transport foundation and still needs a model-specific input schema, cost checks, asset persistence and webhook/result handling before paid generation is enabled.
