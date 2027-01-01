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
