# Research-backed engineering decisions
Research checked 2026-12-31 against official documentation.

## Durable execution
Use a durable workflow engine rather than keeping a single HTTP request open. Temporal documents event-history replay, recovery after worker crashes, timers/signals, retries and long-lived workflows. The database-backed runner in this first prototype is a local bootstrap; Temporal integration is a planned infrastructure milestone.

## Media generation
Use provider adapters. fal provides a unified API for image, video, audio and multimodal models, with a queue API for longer requests, status tracking, retries and webhooks. Keep endpoint IDs configurable because capabilities and pricing change.

## Feature-film granularity
Represent production as project -> act/sequence -> scene -> shot -> take -> asset. A 90-minute film with an illustrative average of six seconds per shot implies about 900 shots. This is only a planning estimate. Each shot needs prompts, references, camera plan, attempts, approvals and continuity notes.

## Rendering and assembly
Blender supports background command-line rendering and frame-range rendering. FFmpeg handles media input, output, transcoding, filtering and concatenation. The edit decision list must be explicit and versioned; do not blindly concatenate arbitrary clips.

## Publishing
Publishing is a separate permissioned integration. TikTok Content Posting API requires app registration, product access, user authorization and audit for public direct posting; unaudited direct posts are private-only. YouTube videos.insert requires authorized media upload and metadata. Keep publishing disabled until account connections and permissions are approved.

## Cost and rights
Every media request needs provider/model, estimate, duration/resolution, project budget, idempotency key and retry ceiling. Require approval before crossing spend thresholds. Preserve reference rights, voice/likeness consent and provenance. Never commit secrets.

## Reality check
This prototype does not generate finished films. It tracks production workflows and shot plans. High-end studio quality requires art direction, consistent character assets, animation/layout, compositing, sound, editing, review and significant compute. No API guarantees Disney-level output.
