# CreatorOS

**Multi-agent AI film and content production studio.**

CreatorOS is designed to coordinate long-form film, anime, 2D animation, cinematic 3D and short-form production through durable workflows and specialist agents.

## Current capabilities
- FastAPI backend with project and agent endpoints.
- Feature-film production pipeline with explicit review/approval gates.
- Scene and shot planning data model.
- Durable workflow integration using Temporal (optional runtime service).
- Initial fal queue adapter for asynchronous video generation (requires server-side credentials and a configured endpoint).
- Browser dashboard for creating and listing productions.
- Mock provider remains the default; it does not spend credits or generate media.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn creatoros.main:app --reload
```
Open http://127.0.0.1:8000. API docs: http://127.0.0.1:8000/docs.

## Configure video generation
Set `CREATOROS_FAL_KEY` and `CREATOROS_FAL_VIDEO_ENDPOINT` in the server environment. Choose an endpoint only after checking its live input schema and price. The key must never be placed in frontend code or committed.

## Important
The current provider integration is an adapter foundation, not a turnkey film generator. Model schemas differ; the initial generic adapter expects the configured endpoint to accept a `prompt` field. Feature-film quality requires approved character references, storyboard/keyframes, continuity checks, revisions, sound, editing and human review.

See `docs/ARCHITECTURE.md`, `docs/RESEARCH_AND_PROVIDER_STRATEGY.md`, and `docs/FEATURE_FILM_COST_MODEL.md`.
