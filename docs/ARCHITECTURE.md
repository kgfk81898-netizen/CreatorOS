# CreatorOS architecture

## Product boundary
CreatorOS is an orchestration and production-management system. It does not pretend that an LLM alone can render a feature film. It coordinates external models and deterministic media tools, stores every artifact and decision, and validates continuity before a cut is accepted.

## Production lifecycle
1. Development: brief, genre, audience, runtime, format, references and rights constraints.
2. Pre-production: screenplay, story bible, character bibles, locations, shot list and storyboard.
3. Production: shot jobs dispatched to image/video/3D/voice providers.
4. Post-production: edit assembly, dialogue, music, sound design, subtitles and color.
5. Quality: script coverage, continuity, visual consistency, audio checks and human approval.
6. Delivery: master export, captions, credits and platform-specific packages.

## Long-running execution
A project is not one giant request. It is a graph of small, restartable tasks. Each task has a stable ID, status, attempt count, input/output metadata and checkpoint. Workers claim ready tasks, save outputs, and then unlock dependent tasks. A restart resumes pending work. Provider calls must be idempotent where supported and paid retries require explicit policy.

## Agent roles
- Showrunner: owns the creative brief and resolves conflicts.
- Researcher: verifies factual and reference material.
- Screenwriter: drafts screenplay and revisions.
- Story editor: checks structure, pacing, character arcs and dialogue.
- Art director: defines visual language and style bible.
- Character designer: maintains canonical character references.
- Director: turns scenes into shot plans and performance intent.
- Cinematography planner: framing, lens language, camera movement and lighting.
- Layout / storyboard: establishes geography and shot continuity.
- Animation director: motion, timing, staging and acting.
- Production coordinator: schedules shots, dependencies and budgets.
- Sound team: dialogue, voice, music and sound effects.
- Editor: assembles shots into sequences and a final cut.
- Continuity supervisor: tracks props, costume, screen direction, time and character appearance.
- QA critic: reviews outputs against measurable acceptance criteria.
- Publisher: packages and publishes only with user-granted authorization.

## Quality gates
No generated shot is considered final merely because a provider returned a file. It must pass technical checks (duration, resolution, codec, audio), continuity checks, creative review and any required human approval. Rejected shots return to a bounded revision loop with feedback.

## Provider strategy
Adapters isolate vendor APIs. Keep model selection, cost estimation, generation, polling and asset retrieval behind provider interfaces. Never hardcode secrets. The first milestone uses a mock provider so the full workflow can be tested without paid credits. Real provider adapters are added only against documented APIs and user-approved budgets.

## Feature-film reality
A 60–120 minute production requires thousands of coordinated decisions and often many shots. Stable characters require reusable references, controlled seeds or identity features where available, 3D rigs or compositing where appropriate, and human review. Disney-level quality is an aspiration, not a claim or guaranteed output.
