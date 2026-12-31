# Research and provider strategy (reviewed 2026-12-31)

## Findings
- Video generation is exposed through asynchronous task/queue APIs, not as a synchronous render call. The application must persist provider request IDs, poll or receive callbacks, and store resulting media metadata.
- fal offers a unified catalog spanning image, video, audio, speech and 3D, plus queue submission, status tracking and result retrieval. This is useful for a first adapter and model experimentation, but model-specific schemas and prices still differ.
- Runway exposes versioned API endpoints and task-based image-to-video generation. It is a second provider adapter candidate, not a dependency of the core orchestration system.
- Luma exposes video generation with prompt, model, resolution, duration, keyframes and callback URL. Its API is another candidate for later provider adapters.
- Current public video pricing is high enough that feature-film generation must be budgeted shot-by-shot. Public examples include rates around $0.05/sec for some lower-cost models, $0.13-$0.17/sec for some higher-quality options, and $0.15-$0.40/sec for some Veo/Seedance configurations. Exact prices vary by endpoint, resolution, audio, and account.
- Character consistency is better approached with persistent character bibles, reference-image sets, approved keyframes, and model endpoints that accept references/elements/keyframes. It is not solved by repeating a textual character description alone.
- Blender can render headlessly from the command line, making it a viable optional 3D/animation render backend. It does not replace character modeling, rigging, animation, lighting, or art direction.
- Temporal is appropriate for multi-hour/day workflows: event history makes workflow state durable; activities isolate external calls and can be retried; non-deterministic API/LLM calls belong in Activities, not workflow code.

## Cost reality check
A 90-minute film is 5,400 seconds of final runtime. If every final second were generated once at $0.05/sec, the raw generation subtotal would be $270. At $0.15/sec it would be $810; at $0.40/sec it would be $2,160. These are mathematical lower-bound illustrations, not production budgets. They exclude failed generations, alternate takes, retries, upscaling, image references, voice, music, storage, rendering, editing, and human review. If the average final shot is 5 seconds, a 90-minute film has 1,080 final shots before alternate takes.

## Architecture decisions
1. Keep the provider API behind adapters. Do not hard-code a single model.
2. Submit asynchronous jobs and persist request/status/result URLs. Do not hold HTTP requests open while a video renders.
3. Separate planning from paid generation. Script, story bible, shot list, storyboard and prompts should be reviewable before spend.
4. Add per-project budgets, estimated cost, hard spending caps, and approval before paid batches.
5. Keep provider API keys server-side only. Never expose them to the browser or commit them to Git.
6. Track character and location references as versioned production assets; require continuity review before a shot is accepted.
7. Use Temporal for orchestration and retries, but keep provider calls and LLM calls in Activities. Make paid activities idempotent to avoid duplicate charges.
8. Use Blender/FFmpeg as optional deterministic post-production tools for 3D rendering, assembly, transcoding and audio/video packaging.

## Provider roadmap
- First: fal queue adapter for fast model experimentation.
- Next: direct Runway adapter for a second independent provider.
- Next: Luma adapter with keyframes/callback support.
- Later: Blender render worker and FFmpeg post-production worker.
- Before production: add object storage, webhook signature checks, quota/budget enforcement, idempotency ledger and provider contract tests.

## Important limitations
CreatorOS is an orchestration platform, not a proprietary foundation video model. It can create a production workflow and route work to external services, but Disney-grade quality is not guaranteed by code or agent count. Quality depends on model capabilities, assets, directorial control, consistency, revision budget, compositing, and human creative review.
