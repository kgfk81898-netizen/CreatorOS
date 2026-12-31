# Production orchestration and rendering architecture

## Research-backed production decisions

### Performance-driven character animation
Runway's documented `POST /v1/character_performance` uses an Act-Two character image/video plus a 3–30 second performance reference video. It is suited to selected dialogue or acting shots where a controlled human performance is available. It is not a full-scene 3D animation system and should not be treated as a universal animation backend.

### Keyframe-directed video generation
Luma Ray 3.2 supports start/end anchor frames and multi-keyframe image-to-video. Multi-keyframe inputs can place up to 64 guide images at specified output frame indexes. This is useful for controlled motion beats, but every shot still needs validation and editorial approval.

### Durable orchestration
Temporal signals are durable messages to a running workflow. Workflows should wait for a task or a signal instead of exiting merely because no task is immediately ready. Network calls, database work and model calls belong in Activities, not deterministic Workflow code. Activities require bounded retries, heartbeats for long work and idempotency around paid submissions.

### Rendering and assembly
Blender supports headless background rendering. For long renders, use numbered image sequences rather than writing directly to a single video file: a failed render can resume without losing every prior frame. FFmpeg's concat demuxer can join compatible streams, but source clips must have matching stream layouts and timestamps must be checked.

## CreatorOS implementation in this revision
- Characters, reference assets, locations and props are persisted per project.
- Shots can declare characters, references, locations and props.
- The fal prompt assembly includes the canonical descriptions and selected approved references as text/URLs. It still needs model-specific input adapters to attach actual image inputs correctly.
- A continuity preflight checks metadata consistency; it is not a vision-based similarity judge.
- Temporal now has a wake signal and a wait loop when no task is ready, rather than immediately completing with an ambiguous waiting status.
- The project is marked completed only after every pipeline task is completed; failed tasks mark it failed.

## Important gaps
1. Existing SQLite databases are not upgraded by SQLAlchemy `create_all`; a schema migration system is required before upgrading a deployed database.
2. The current generic fal adapter cannot represent every model's image/video reference schema.
3. Visual identity checks, shot review UI, Blender worker, FFmpeg render jobs and project-wide cost enforcement remain future implementation tasks.
