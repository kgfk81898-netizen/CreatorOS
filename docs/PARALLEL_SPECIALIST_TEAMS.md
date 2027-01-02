# Parallel specialist-team orchestration

CreatorOS uses specialist departments that work concurrently when their inputs are ready. This is intentionally different from running every role in one serial chain or asking one general agent to do every job.

## Departments

- Story: showrunner, researcher, screenwriter, story editor.
- Visual design: art director, character designer, environment designer.
- Direction and motion: director, storyboard artist, animation director.
- Sound: sound designer and voice director.
- Music: composer.
- Production and finishing: production coordinator, editor, continuity supervisor, QA critic and publisher.

## Parallel dependency graph

After screenplay review, five departments become eligible together: visual bible, character bible, locations, sound design and voice direction, plus music direction. The director's shot plan waits only for character and location references. Storyboards wait for the shot plan and visual bible. Animation waits for storyboards and character references. Scheduling combines animation, sound, voice and music plans. Production, continuity, edit, QA and delivery then follow their actual dependencies.

The Temporal worker claims up to six READY tasks in one batch, runs those tasks concurrently using separate database sessions, and returns each result for its own human review. Approval of a task unlocks only the tasks that depend on it. The batch size is a safety/concurrency limit, not a permanent limit on the number of departments.

## Shared project context

Each team receives the project brief and the available upstream production artifacts. Its output is saved against the project task and becomes context for downstream teams. Canonical character, location, prop, voice and style references should be treated as versioned project assets; downstream work must reference those canonical IDs rather than silently inventing replacements.

## External tool strategy

- **Comfy MCP / ComfyUI:** broad creative workflow surface for image, video, audio, 3D, model discovery, templates and batch runs. It is a candidate shared execution gateway for the visual, motion, sound and 3D departments.
- **Runway Media Router:** capability-filtered image/video/audio routing with configurable quality, latency and price preferences. Use as a model-selection layer, not as the only provider.
- **Existing direct adapters:** retain direct fal, Luma, Runway, ElevenLabs, Sync Labs and Meshy integrations where they expose controls or workflows not covered by a common router.
- **Unreal MCP / Blender / Unity / Godot bridges:** editor-side execution for scene construction, materials, animation, simulation and rendering. Keep editor bridges on local/private networks and allowlist tools.

A catalog entry or a reachable MCP server is not proof that a provider account is authenticated or that a paid generation works. Each connection needs a health check, capability discovery, credential validation, cost metadata, output archival and end-to-end tests.

## Safety and reliability

- LLM planning tasks can run concurrently within a bounded worker pool.
- Media generation is still a separate side-effecting job and must keep explicit per-operation approval and budget ceilings.
- Do not automatically retry a provider submission when the outcome is unknown; the original job may still be running and chargeable.
- Keep individual team review gates. One team's output must not silently become final merely because another team completed.
- Persist task state, provider task IDs, artifacts, hashes, model/provider provenance, costs and approvals.
- A failed specialist should be isolated and reported; independent tasks in the same batch should still return their own outcomes.

## Current implementation boundary

The current code changes add specialist roles, a parallel dependency graph and a Temporal batch activity that executes up to six READY production-planning tasks concurrently. It preserves per-task review and the existing single-task activity for older workflow histories. This is a real orchestration change, but it does not yet connect Comfy MCP, Runway Media Router or the editor bridges automatically, nor does it make the current shot-generation pipeline a fully parallel media render farm. Those connectors require credentials, provider-specific adapters, health checks, archival and integration tests.


## Model routing per department

LiteLLM task routing now supports separate configured model aliases for:
- visual design and character design: `CREATOROS_LITELLM_MODEL_VISUAL`
- environment and location design: `CREATOROS_LITELLM_MODEL_ENVIRONMENT`
- animation, storyboards, shot planning and shot production: `CREATOROS_LITELLM_MODEL_ANIMATION`
- sound design, voice direction and music direction: `CREATOROS_LITELLM_MODEL_AUDIO`

If a specialist alias is empty, routing falls back to the existing creative or default model. This keeps the deployment usable with one model while allowing teams to use different models when configured. The model list endpoint reports these aliases without exposing credentials.

## Production connector details researched

- ComfyUI exposes an HTTP prompt queue, history endpoints and WebSocket progress events. CreatorOS already has a guarded workflow submit/queue/history adapter; workflow submission requires explicit approval and uses only the configured ComfyUI endpoint.
- fal's durable queue supports parallel submissions, status/result retrieval, cancellation and webhooks. Media jobs should be tracked independently from planning tasks and archived after completion.
- Runway Dev now documents a multi-provider model catalog and router with quality, latency and cost preferences. CreatorOS catalogs it as a shared media-routing option; the direct Runway generation adapter remains distinct.
- ElevenLabs exposes voice design, text-to-dialogue, sound effects, dubbing, music and word-level alignment. The sound department can use these capabilities, but each endpoint needs its own job schema and voice-rights checks.
- OpenTimelineIO is an editorial interchange format for clips, tracks, transitions, markers and timing; it references media files rather than embedding them. It should connect CreatorOS editorial decisions to NLEs, not be mistaken for a renderer.

Official references: https://docs.comfy.org/development/comfyui-server/comms_routes ; https://fal.ai/docs/documentation/model-apis/inference/queue ; https://docs.dev.runwayml.com/guides/models/ ; https://elevenlabs.io/api ; https://opentimelineio.readthedocs.io/


## Hosted Comfy Router integration

CreatorOS now has a separate Comfy Router adapter in addition to the existing self-hosted ComfyUI workflow adapter. It exposes authenticated endpoints to:
- list hosted models without running a generation;
- fetch a model's OpenAPI input schema;
- submit a model-native request to the durable queue;
- poll request status and collect the native result.

Configure `CREATOROS_COMFY_ROUTER_API_KEY` as a server-side secret. The model ID and request body must come from the live catalog/schema, not guessed fields. Each paid submission requires explicit approval and an idempotency key. If a submission times out, reuse the same key for the exact same request; do not create a new request until the original outcome is known. Poll according to `Retry-After`, collect within the provider retention window, and download expiring media URLs to durable storage.

Endpoints:
- `GET /integrations/comfy-router/models`
- `GET /integrations/comfy-router/models/{provider}/{model}/schema`
- `POST /integrations/comfy-router/models/submit`
- `GET /integrations/comfy-router/models/{provider}/{model}/requests/{request_id}/status`
- `GET /integrations/comfy-router/models/{provider}/{model}/requests/{request_id}`

This is an API integration surface committed to the branch. It is not connected to a Comfy workspace until the secret is configured, and no generation was run while implementing it.
