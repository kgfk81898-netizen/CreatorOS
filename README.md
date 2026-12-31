# CreatorOS

A multi-agent AI production studio for long-form films, animation, anime, and short-form content.

## Vision
CreatorOS coordinates specialist agents across development, pre-production, production, post-production, quality review, and publishing. Long-running projects are durable: work is checkpointed and can resume after restarts.

## Current status
This repository is being bootstrapped. The first milestone is a working orchestration backend with a durable project/job model and provider adapters. It is not yet a Disney-level film generator; visual quality depends on connected generation, animation, voice, and rendering providers.

## Planned architecture
- API: FastAPI service
- Orchestration: explicit workflow state machine and specialist agent roles
- Persistence: SQLite for local development; PostgreSQL for production
- Worker: resumable task execution with checkpoints and retries
- Media: provider adapters for image, video, speech, music, and rendering
- Quality: script, continuity, shot, audio, and final-cut review gates

See `docs/ARCHITECTURE.md` and `docs/ROADMAP.md`.
