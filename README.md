# CreatorOS

A multi-agent AI production studio for feature films, anime, 3D animation and short-form content.

## Run locally

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn creatoros.main:app --reload
```

Open http://localhost:8000 for the production dashboard and http://localhost:8000/docs for the API.

## Durable execution

Start a Temporal server separately, then run:

```bash
python -m creatoros.temporal_worker
```

Create a project in the dashboard, then call POST /projects/{project_id}/start-durable. Each stage is saved and enters human review. Approve a stage through POST /projects/{project_id}/durable-approve/{task_id}. See [docs/DURABLE_WORKERS.md](docs/DURABLE_WORKERS.md).

## What works now

- Dashboard for creating and selecting projects.
- Specialist agent registry and staged production workflow.
- Database-backed projects, tasks, scenes and shot plans.
- Human approval gates.
- Temporal workflow/worker integration for durable stage orchestration.
- Optional fal queue adapter foundation.

## What does not work yet

The mock provider does not generate actual media. The fal adapter is not yet connected to the shot workflow and still needs model-specific request schemas, cost controls, result/webhook handling and asset storage. Blender/FFmpeg rendering, character reference management, timeline editing, authentication, billing and social publishing are future milestones.

CreatorOS is not currently a Disney-level film generator. This repository is an early engineering prototype for the production system needed to build one.
