# Storyboard and Shot Director Engine

## Research findings and design choices

### Reference-driven generation is model-specific
Luma Ray 3.2 exposes a dedicated asynchronous generation API. Its multi-keyframe mode accepts parallel arrays of image references and frame indexes; for Ray 3.2 the documented frame grid is 24 fps and supported durations differ by endpoint. This is materially stronger than placing image URLs inside a text prompt. CreatorOS therefore stores start/end/keyframe references as structured shot fields. The existing generic fal adapter is not yet a Luma adapter and must not be assumed to serialize these fields correctly.

### Editorial interchange
OpenTimelineIO is an editorial interchange API for clip order, duration, tracks, transitions, markers and metadata. It references media externally; it is not a media container. The right architecture is to keep CreatorOS as the production database and export a timeline to OTIO for editorial tools, rather than trying to use a video file as the project's source of truth.

### Rendering and assembly
Blender supports headless rendering and frame-range rendering through its command line. Render image sequences for recoverability. FFmpeg's concat demuxer expects compatible stream layouts, codecs and time bases; do not blindly concatenate heterogeneous generated clips. Normalize clips or use a filter-based assembly pipeline when stream layouts differ.

### Durable paid operations
Temporal Activities can execute more than once. Paid provider submission must therefore use a durable idempotency key and a persisted submission state before making the external request. A status poll is safe to retry; a paid submit is not safe to repeat unless the provider supports idempotency or CreatorOS reconciles an ambiguous timeout by request ID.

## Implemented in CreatorOS
- Shot records now hold framing, shot type, angle, movement, lens, aspect ratio, frame rate, blocking, action beats, dialogue, sound, lighting, start/end frame references, keyframe URIs, transitions and edit notes.
- The generation prompt includes the creative and cinematographic specification.
- `GET /projects/{project_id}/storyboard` returns an ordered storyboard report with scene/shot duration totals and coverage warnings.
- `GET /projects/{project_id}/shots` returns the expanded shot fields.

## Luma Ray 3.2 adapter details
- Uses POST /v1/generations and GET /v1/generations/{id} with Bearer authentication.
- Sends model ray-3.2, type video, resolution, aspect ratio and duration.
- Sends either start/end anchor frames or parallel keyframe/keyframe-index arrays; never both.
- Validates duration (5s/10s), aspect ratio, resolution, HTTPS references, keyframe count, index uniqueness and frame bounds.
- Completed MP4 URLs are presigned and expire after approximately one hour. The current adapter exposes the URL but does not yet copy the bytes to durable storage.
- No live paid generation was submitted during implementation.

## Not yet implemented
- Luma Ray 3.2 model-specific adapter now sends keyframes and frame indexes using the documented request schema (5s/10s only).
- OTIO JSON picture cut-list export is implemented; import and NLE round-trip tests remain.
- Automated storyboard image generation and visual review.
- Visual continuity scoring using image/video embeddings or vision models.
- Blender render worker, FFmpeg normalization/mix/render jobs.
- A transaction/outbox pattern and provider-supported idempotency key for paid generation.
- Database migrations for existing installations.

## Shot design quality gates
A shot is not production-ready merely because it has a prompt. It should have a purpose in the scene, a composition/framing, camera angle and movement, subject blocking, timed action beats for longer shots, continuity references, and a defined transition/edit intent. The report currently flags missing coverage; it does not claim to judge cinematic quality automatically.


## Durable media ingestion (implemented)
- Archive endpoint re-polls Luma to obtain a fresh one-hour presigned output URL, then downloads the video immediately.
- Downloads are restricted to HTTPS S3 hostnames, redirects are disabled, content type and maximum size are checked, and files are written atomically.
- SHA-256 is calculated during streaming; ffprobe verifies a video stream and returns codec/dimension/frame-rate metadata.
- Current archive target is local server disk. Cloud object storage replication, retention policies, retries/resume, and end-to-end render orchestration remain future work.
