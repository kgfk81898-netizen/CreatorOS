# CreatorOS

Multi-agent AI film and content production studio for feature films, anime, 2D animation, cinematic 3D and short-form work.

## Current capabilities
- FastAPI project and specialist-agent API.
- Feature-film workflow with review gates and optional Temporal durability.
- Scene and shot planning.
- Character bibles and reference-asset records.
- Shot-level character/reference assignment.
- Rule-based continuity preflight endpoint.
- Explicit per-shot paid-generation approval gate.
- Initial async fal queue adapter (requires model-specific configuration and server credentials).
- Browser dashboard for project creation and listing.

## Run locally
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn creatoros.main:app --reload
```
Open http://127.0.0.1:8000 and API docs at /docs.

## Character continuity API
- POST /projects/{project_id}/characters
- GET /projects/{project_id}/characters
- POST /projects/{project_id}/references
- GET /projects/{project_id}/references
- POST /projects/{project_id}/scenes/{scene_id}/shots
- GET /projects/{project_id}/continuity-report
- GET /projects/{project_id}/storyboard
- POST /projects/{project_id}/shots/{shot_id}/approve-generation
- POST /projects/{project_id}/shots/{shot_id}/generate (requires approval)

The continuity report checks metadata and reference assignment. It does not yet use computer vision to judge visual similarity. Paid generation requires a separate shot-level approval and a user-supplied cost estimate; project-wide budget enforcement is not implemented yet.

## MiniMax H3 async provider adapter

The repository includes a provider adapter for the official MiniMax H3 video
generation V2 API. Set `CREATOROS_MINIMAX_API_KEY` on the backend only; never
put this credential in Floot or browser code.

The adapter supports validated text-to-video requests for H3, H3 Highspeed,
H3 Lite, H3 Max, H3 Max Turbo, H3 MG and H3 NC, including model-specific
resolution and duration limits. It submits to
`POST https://api.minimax.io/v2/video_generation` and polls
`GET /v2/query/video_generation/{task_id}`.

Example preview configuration:
- Model: `MiniMax-H3-Lite`
- Resolution: `480P`
- Duration: `5` seconds
- Aspect ratio: `16:9`
- Audio: disabled

The documented H3 API requires a Pay-as-you-go MiniMax API account. Pricing
varies by model and resolution; the adapter does not submit paid requests by
itself. The adapter is not yet registered in the production shot-generation
route, and webhook verification, durable task persistence, output download /
archive, and end-to-end Floot integration remain follow-up work. Network
timeouts during submission must be treated as an unknown outcome, not as
permission to submit a duplicate paid job.

## Luma Ray 3.2 provider
Set `CREATOROS_LUMA_API_KEY` on the server. Approve a shot with POST /projects/{project_id}/shots/{shot_id}/approve-generation, then submit with POST /projects/{project_id}/shots/{shot_id}/generate-luma and poll with GET /projects/{project_id}/shots/{shot_id}/generation-luma. This adapter supports 5s/10s Ray 3.2 requests and structured start/end or multi-keyframe references. Luma output URLs expire after about one hour; copy generated media to durable object storage before expiry.

## Durable media archive and QC
After a Luma job completes, POST /projects/{project_id}/shots/{shot_id}/archive-luma to refresh its one-hour output URL, download the MP4 to `CREATOROS_MEDIA_STORAGE_DIR`, calculate SHA-256, enforce a maximum byte size, and run ffprobe to confirm a video stream exists. Install FFmpeg (including ffprobe) on the server. The archive endpoint accepts HTTPS S3 output hosts only and does not follow redirects. This is local disk storage, not cloud backup; configure backups before production use.

## Automatic picture assembly
POST /projects/{project_id}/assemble-picture-cut requires every shot to have archived local media. It validates the local files with ffprobe, normalizes each clip to 1920x1080/24fps H.264, and creates a silent review-cut.mp4 using FFmpeg's concat filter. This is intentionally a picture-only first assembly pass: it does not mix dialogue/music/effects, render transitions, add subtitles, or judge visual continuity. Install FFmpeg and ffprobe on the worker host. Configure CREATOROS_FFMPEG_BINARY, CREATOROS_FFPROBE_BINARY and CREATOROS_ASSEMBLY_TIMEOUT_SECONDS as needed.

## Lip synchronization
Configure CREATOROS_SYNC_API_KEY server-side. POST /projects/{project_id}/shots/{shot_id}/lipsync accepts public HTTPS video/audio URLs, a Sync Labs model (default sync-3), an idempotency key and explicit paid-generation approval. The shot must already be approved. Poll GET /projects/{project_id}/shots/{shot_id}/lipsync/{generation_id}; terminal statuses include COMPLETED, NO_OP, FAILED and REJECTED. This currently uses provider-accessible HTTPS URLs, not local file uploads. It does not automatically download/archive the provider output into the project yet.

## Character dialogue generation
Configure CREATOROS_ELEVENLABS_API_KEY and optionally CREATOROS_ELEVENLABS_MODEL_ID (default eleven_multilingual_v2). POST /projects/{project_id}/generate-dialogue accepts ordered dialogue lines with project character IDs and ElevenLabs voice IDs. It generates one MP3 per line using the with-timestamps endpoint, stores character-level alignment JSON, and writes dialogue-manifest.json. Character voice IDs are supplied per request; the endpoint does not clone voices or infer the character's voice profile. Review generated lines before release.

## Audio finishing and subtitles
POST /projects/{project_id}/finish-film accepts 1-32 existing audio files inside the project's media directory, per-track start offsets and gains, plus optional caller-timed subtitle cues. It mixes audio with FFmpeg amix, applies EBU R128 loudnorm targeting -16 LUFS / -1.5 dBTP, and embeds subtitles as MP4 mov_text. It does not synthesize voices, transcribe dialogue or auto-align captions. Supply licensed audio and review the mix before release.

## Audio finishing and subtitles
POST /projects/{project_id}/finish-film accepts 1-32 existing audio files inside the project's media directory, per-track start offsets and gains, plus optional caller-timed subtitle cues. It mixes audio with FFmpeg amix, applies EBU R128 loudnorm targeting -16 LUFS / -1.5 dBTP, and embeds subtitles as MP4 mov_text. It does not synthesize voices, transcribe dialogue or auto-align captions. Supply licensed audio and review the mix before release.

## Editorial export
GET /projects/{project_id}/timeline.otio exports an OTIO JSON picture cut list. Shots without media are exported as missing references so the planned edit can be reviewed before generation. Transition intentions are retained in CreatorOS metadata; NLE-specific transition rendering is not automatically created.

## Video provider
Configure `CREATOROS_FAL_KEY` and `CREATOROS_FAL_VIDEO_ENDPOINT` server-side. The endpoint input schema is model-specific; verify it before enabling paid jobs. Never expose API keys in frontend code or commit them.

## Durable workflow
Start a project workflow with POST /projects/{project_id}/start-durable. Approve the current review stage through POST /projects/{project_id}/durable-approve/{task_id}. POST /projects/{project_id}/wake signals the workflow after external work makes progress. Run the worker with `python -m creatoros.temporal_worker`.

## Important
CreatorOS is an orchestration and production-management platform, not a proprietary video foundation model. It cannot currently promise Disney-level output. Quality depends on provider models, approved visual references, animation/control workflows, shot-by-shot iteration, editing, sound and human creative direction.


## Character performance (Runway Act-Two)
Set CREATOROS_RUNWAY_API_KEY on the server. POST /projects/{project_id}/shots/{shot_id}/character-performance accepts a character image or video plus a 3–30 second actor reference video, aspect ratio, expression intensity (1–5), optional seed, and explicit paid-generation approval. Poll GET /projects/{project_id}/shots/{shot_id}/character-performance/{task_id}; Runway tasks are asynchronous and should not be polled more often than every five seconds. The output is returned by the provider task response. This integration does not yet archive the generated output or automatically pass it into lip-sync and film assembly.

## Android / Termux quick setup

The basic CreatorOS dashboard and API can run locally in Termux on Android. This is a local web app, not an Android APK. The phone and browser must stay available while the local server is running.

1. Install Termux from the official F-Droid client: https://f-droid.org/packages/com.termux/
2. Open Termux and run the following one-line bootstrap command:

```bash
bash -c "$(curl -fsSL https://raw.githubusercontent.com/kgfk81898-netizen/CreatorOS/main/install-termux.sh)"
```

3. When installation finishes, start the server:

```bash
cd "$HOME/CreatorOS" && bash start-termux.sh
```

4. Open Chrome at http://127.0.0.1:8000

The Termux installer uses `requirements-termux.txt` and installs Rust plus native build tools because some Python dependencies (notably Pydantic Core and Greenlet) may need to compile for Android/Bionic rather than use desktop Linux wheels. Compilation can take several minutes. Keep Termux open and prevent the phone from sleeping during installation.

The Android setup is for the local dashboard, project database, and mock workflow only. Temporal durability requires a separate Temporal server. Actual video/audio generation requires provider credentials and may incur provider charges. Do not put provider API keys in the public repository.

## Local multi-agent runtime (no paid LLM API key)

CreatorOS can run its 15 specialist production roles through a locally hosted
[Ollama](https://ollama.com/) model. This is separate from video/audio generation:
the local model drafts research notes, screenplay material, visual bibles,
shot plans, schedules, sound plans, continuity checks and delivery documents.
It does not render video or synthesize audio.

1. Install Ollama on a computer or server with enough memory/compute for the
   selected model, then pull a model suitable for structured long-form writing
   (for example `qwen2.5:14b-instruct`).
2. Make the Ollama HTTP service reachable **only from the CreatorOS backend
   worker**. Do not expose an unauthenticated Ollama port to the public internet.
3. Set these server-side environment variables:

```env
CREATOROS_OLLAMA_BASE_URL=http://127.0.0.1:11434
CREATOROS_OLLAMA_MODEL=qwen2.5:14b-instruct
CREATOROS_OLLAMA_TIMEOUT_SECONDS=1800
CREATOROS_OLLAMA_NUM_CTX=16384
```

Use the actual private network address if Ollama runs on another machine.
No Ollama API key is required. The model must be downloaded separately; model
weights are not bundled with this repository.

When `CREATOROS_OLLAMA_BASE_URL` is empty, CreatorOS intentionally uses
`MockProvider`. Its output is labelled `provider: mock` and `status: simulated`;
it is test scaffolding, not an AI agent. When Ollama is configured, output is
labelled `provider: ollama-local` and remains in `REVIEW` until a human approves it.

Each stage receives the most recent eight upstream stage artifacts as shared
project context. The 16-stage dependency graph, review gates and optional
Temporal workflow remain in control. Temporal is required for durable,
multi-hour orchestration across worker restarts; a reachable Temporal server and
a running `python -m creatoros.temporal_worker` process are separate deployment
requirements. Without Temporal, the synchronous task endpoints are manual
single-stage execution, not an always-on background agent.

The local LLM and the media providers are different layers. fal, Luma, Runway,
ElevenLabs and Sync Labs adapters still require their own server-side credentials
and may incur usage charges. Paid media generation must retain shot-level approval.


## Multi-provider media failover (in progress)

CreatorOS now includes a provider-neutral `MediaFailoverRouter` that can try
multiple registered video providers in priority order. Provider adapters must
implement the same async contract and declare capability support. The router
records which providers were attempted, skips providers whose exact estimate
exceeds the user's approved per-shot cap, and only falls back after a definite
retryable rejection (for example, a confirmed quota-exhausted response).

**Safety rule:** a timeout or lost response after submission is treated as an
unknown outcome. The router stops instead of submitting the same shot to another
vendor, because the original job may still be running and could be billed.
Invalid prompts, safety rejections and other non-retryable errors also stop
fallback. Every vendor still needs its own API credentials, quota and adapter;
this router does not create free credits or automatically connect vendor
accounts.

Potential providers to register as adapters include Runway Dev (multi-lab API
and model router), direct Luma API, direct Kling API, direct BytePlus ModelArk
(Seedance), and fal. Existing Runway character-performance, Luma and fal code
paths should be wrapped by adapters rather than duplicated. PixVerse and
Google Flow are not treated as server-side API providers until their current
API access and terms are verified. This commit adds the routing core and tests;
it does **not** yet register these vendors or connect the Floot UI.


## Unified game, film and AI integrations

CreatorOS now exposes a unified integration catalog:
- `GET /integrations` lists supported game engines, 3D tools, AI model providers, asset libraries and post-production tools.
- `GET /integrations/{integration_id}` returns setup and capability metadata for one integration.
- Optional `?category=game_engine`, `ai_3d_assets`, `ai_video`, `ai_audio`, `film_postproduction`, etc. filters the catalog.

The catalog currently covers Unreal Engine, Unity, Blender, Godot, Meshy, Tripo, ComfyUI, Runway, Luma, MiniMax, fal.ai, ElevenLabs, Sync Labs, Ollama, OpenTimelineIO, FFmpeg, Sketchfab and Poly Haven.

**Important:** this is an integration registry and discovery API, not a claim that every service is already connected. Some existing CreatorOS adapters are implemented; other entries require a local editor/worker bridge, OAuth, provider credentials, or a dedicated adapter and end-to-end tests. No API keys are stored in the repository. Configured environment variables indicate configuration only, not successful connectivity. Paid generation must continue to require explicit approval.

Recommended connection architecture:
1. Local MCP bridges for Unreal, Unity and Blender, restricted to localhost or a trusted private network.
2. Remote API/MCP connections for Meshy, Tripo, Runway, Luma, fal and audio providers.
3. A project-scoped asset pipeline that imports validated GLB/GLTF/FBX/OBJ files, records source/license metadata, and stores durable copies.
4. One asynchronous job contract for submit, status, result, archive, checksum, and quality-control operations.
5. Human approval and per-project cost ceilings before paid generation or destructive editor actions.

Official references:
- Unreal MCP: https://dev.epicgames.com/documentation/unreal-engine/unreal-mcp-in-unreal-editor
- Unity AI and MCP Mode: https://unity.com/features/ai
- Meshy API v2: https://docs.meshy.ai/en/api/v2
- Tripo MCP: https://developers.tripo3d.com/en/mcp
- Runway API: https://docs.dev.runwayml.com/
- Blender Python API: https://docs.blender.org/api/current/
- ComfyUI documentation: https://docs.comfy.org/
- OpenTimelineIO: https://opentimelineio.readthedocs.io/

Security note: Unreal MCP is documented as experimental and local-only by default without authentication. Do not expose its editor endpoint publicly. Use a local bridge with explicit allowlists and approval for high-impact actions.


## MCP editor and tool gateway

CreatorOS includes a real MCP client gateway using the official Python SDK
(`mcp>=2,<3`; Python 3.11+). It currently supports Streamable HTTP MCP servers.
It does not silently discover arbitrary network services or launch arbitrary
local commands.

Configure servers on the backend only with `CREATOROS_MCP_SERVERS`, as a JSON
array. Example for an Unreal Editor MCP endpoint running on the same machine as
the CreatorOS backend:

```env
CREATOROS_API_KEY=replace-with-a-long-random-secret
CREATOROS_MCP_SERVERS=[{"id":"unreal","name":"Unreal Editor","url":"http://127.0.0.1:8000/mcp","allowed_tools":["get_actors","spawn_actor"],"approval_required_tools":["spawn_actor"],"enabled":true}]
```

The tool names above are illustrative: configure the exact names returned by
the editor's own MCP server. Use the endpoint and port shown in that editor's
MCP settings; do not assume every Unreal installation uses the same port.

Authenticated API routes (send `X-CreatorOS-Key`):
- `GET /mcp/servers` — list configured servers without exposing URLs.
- `GET /mcp/servers/{server_id}/tools` — discover allowlisted tools.
- `POST /mcp/tools/call` — invoke one allowlisted tool with JSON arguments.
  Set `approved: true` only after the user explicitly approves that specific
  operation. Tools in `approval_required_tools` are blocked otherwise.

Security constraints: remote servers must use HTTPS; plain HTTP is accepted only
for loopback addresses. URL-embedded credentials are rejected. The CreatorOS API
key must be changed from the insecure default before MCP routes work. Keep
editor MCP servers on localhost/private networks: Epic documents Unreal MCP as
experimental and unauthenticated by default. Do not expose an editor endpoint
to the public internet.

This gateway provides actual MCP discovery and invocation once a server is
configured and reachable. It does not install Blender/Unity/Unreal plugins,
start an editor on the user's device, implement OAuth for every third-party
service, or automatically connect Meshy/Tripo REST APIs. Those are separate
bridges/adapters still to be implemented and tested. A remote service requiring
OAuth or custom authentication is not yet supported by this first gateway.


## Meshy API v2 — text to 3D

Set `CREATOROS_MESHY_API_KEY` on the backend only. The authenticated
`POST /integrations/meshy/text-to-3d` route submits one task to Meshy's v2
`/openapi/v2/text-to-3d` endpoint. It requires `approved: true` for that
specific paid request. Check progress and results with
`GET /integrations/meshy/tasks/{task_id}`, which reads the unified v2 Tasks
endpoint. A timeout after submission is an unknown outcome; check the provider
task list/account before attempting another submission.

Example request body:

```json
{
  "prompt": "A weathered medieval stone watchtower, game-ready, isolated asset",
  "approved": true,
  "ai_model": "meshy-7.5",
  "should_texture": true,
  "texture_model": "meshy-7",
  "target_formats": ["glb"]
}
```

Meshy model output URLs expire. The archive endpoint described below downloads a selected completed output into project storage and records provider/task/license metadata. Confirm the current model and credit cost in your Meshy account before approving a new generation.


## ComfyUI workflow execution

Configure `CREATOROS_COMFYUI_BASE_URL` on the backend (for example,
`http://127.0.0.1:8188` when ComfyUI runs on the same host). Remote ComfyUI
servers must use HTTPS. Optionally set `CREATOROS_COMFYUI_API_TOKEN` if your
deployment uses a bearer token. Do not expose an unauthenticated ComfyUI
instance to the public internet.

CreatorOS exposes authenticated routes (send `X-CreatorOS-Key`):
- `POST /integrations/comfyui/workflows` — submit a ComfyUI API-format workflow.
  The request must include `approved: true` for this execution.
- `GET /integrations/comfyui/queue` — inspect running and pending queue items.
- `GET /integrations/comfyui/history/{prompt_id}` — retrieve completed workflow
  history and output metadata.

Export workflows in ComfyUI's API format, not the ordinary UI workflow JSON.
The adapter submits to `/prompt` and checks `/queue` and
`/history/{prompt_id}`. The archive endpoint described below can download a selected completed image from ComfyUI history into project storage. Workflow templates, node compatibility checks and WebSocket progress remain follow-up work.


## Project-scoped asset registry

CreatorOS now has a first durable asset-registration layer built on the existing
project media directory and `ReferenceAsset` records:

- `POST /projects/{project_id}/assets/register-local` registers a file that
  has already been downloaded into that project's media directory.
- `GET /projects/{project_id}/assets` lists registered assets and their
  provider/task provenance, declared license, media type, byte size and SHA-256.
- Optional `shot_id` on registration attaches the asset ID to that shot's
  `reference_asset_ids` list.

Registration rejects absolute paths, traversal outside the project directory,
missing files, unsupported extensions, empty files and files over
`CREATOROS_MEDIA_MAX_BYTES`. Supported initial formats include GLB, GLTF,
OBJ, FBX, USD/USDZ, PNG/JPEG/WebP, MP4/MOV, WAV/MP3 and FLAC.

Example registration:

```json
{
  "file_path": "generated/hero-character.glb",
  "label": "Hero character — Meshy",
  "kind": "model",
  "provider": "meshy",
  "task_id": "provider-task-id",
  "license": "Record the license actually granted by the source",
  "shot_id": "optional-shot-id",
  "approved": false
}
```

The file must already exist at
`CREATOROS_MEDIA_STORAGE_DIR/{project_id}/generated/hero-character.glb`.
This registration endpoint does not fetch arbitrary URLs and therefore does
not create an SSRF download surface. It also does not yet automate downloading
Meshy/ComfyUI outputs; provider-specific secure download adapters are the next
step. A registered file is local to the backend host, not replicated cloud
storage. Back up the media directory together with the database.


### Import completed Meshy models

A completed Meshy task can now be archived directly into a CreatorOS project:

`POST /projects/{project_id}/assets/archive/meshy/{task_id}`

Send the authenticated `X-CreatorOS-Key` header and a body such as:

```json
{
  "format": "glb",
  "label": "Hero character model",
  "license": "Record the license granted by the provider",
  "shot_id": "optional-shot-id",
  "approved": true
}
```

The route checks that the Meshy task succeeded, selects the requested output
format, downloads only from HTTPS Meshy-owned hostnames without following
redirects, enforces the configured size limit, calculates SHA-256, stores the
file under the project media directory and creates a project asset record.
Signed URL query strings are stripped from stored provenance metadata.

This route imports an existing completed task; it does not submit a new
generation or incur a generation charge. The user must still explicitly
approve the import. If a provider changes its output CDN to a hostname outside
the current allowlist, the import is rejected until that host is reviewed and
added deliberately.


### Import ComfyUI images into a project

After a ComfyUI workflow completes, CreatorOS can list the image outputs
contained in its history and import one selected output:

`POST /projects/{project_id}/assets/archive/comfyui/{prompt_id}`

Authenticated request example:

```json
{
  "node_id": "9",
  "filename": "ComfyUI_00001_.png",
  "subfolder": "",
  "output_type": "output",
  "label": "Night street concept frame",
  "kind": "generated_asset",
  "license": "Record the license applicable to this workflow and its models",
  "shot_id": "optional-shot-id",
  "approved": true
}
```

The archive route checks the selected filename/node/subfolder/type against the
actual ComfyUI task history before downloading it from the configured server's
`/view` endpoint. Redirects are disabled, only PNG/JPEG/WebP images are
accepted, and downloads are limited to 100 MB (or the lower configured media
limit). The image is stored under the project media directory, hashed, and
registered as a project asset. No new workflow is submitted and no generation
credits are spent by importing a completed output.

The ComfyUI server must be reachable from the CreatorOS backend. A server
running only on the user's separate device is not automatically reachable;
configure a secure local bridge or trusted HTTPS endpoint first.

## Internet, model gateway and tool orchestration

See [AI connectivity and orchestration architecture](docs/AI_CONNECTIVITY_ORCHESTRATION.md) for the planned research, model-routing, tool-registry, worker and approval layers.

The integration catalog now includes planned entries for Brave Search, LiteLLM Proxy, ACP coding agents and a private creative worker. These entries are discovery metadata only: they do not mean the adapters or external connections are implemented. The current internet-search adapter, unified multi-model router, persistent orchestration ledger and authenticated worker bridge remain to be built and tested.

## Internet research API

Configure `CREATOROS_BRAVE_SEARCH_API_KEY` on the backend, then call
`POST /research/search` with the `X-CreatorOS-Key` header and a JSON body:

```json
{
  "query": "latest open source tools for cinematic 3D production",
  "count": 10,
  "country": "CA",
  "search_lang": "en",
  "freshness": "pm"
}
```

Supported freshness values are `pd` (day), `pw` (week), `pm` (month) and
`py` (year). The response stores normalized result URLs, titles, snippets and
retrieval time. It is search metadata only: it does not fetch or verify full page
content. A separate SSRF-safe page retrieval and source-verification service is
required before research packs can claim full-page evidence. Keep the Brave key
server-side; Brave requires it in the `X-Subscription-Token` header.

## Multi-model gateway

CreatorOS can now route specialist workflow tasks through an optional
OpenAI-compatible LiteLLM Proxy. Configure `CREATOROS_LITELLM_BASE_URL`,
`CREATOROS_LITELLM_MODEL`, and optionally `CREATOROS_LITELLM_API_KEY`.
When both the gateway URL and model are set, the workflow runner selects
LiteLLM first; otherwise it selects configured Ollama, then deterministic mock
mode. Generated outputs remain drafts for human review.

Authenticated `GET /ai/models` reports configured runtimes and the runner's
selection policy. It deliberately reports `configuration_only`: it does not
claim the gateway or local model is reachable until a separate health check is
implemented. LiteLLM must be deployed and configured independently; CreatorOS
does not provision provider accounts, API credits, or subscriptions.

The authenticated `GET /ai/models/health` endpoint checks the configured
LiteLLM `/v1/models` and/or Ollama `/api/tags` endpoints without generating
content. This verifies endpoint reachability and reports the available model
count; it does not prove that every configured model can successfully complete
a generation request.

LiteLLM can optionally route pipeline stages to separate model aliases using
`CREATOROS_LITELLM_MODEL_RESEARCH`, `..._WRITING`, `..._CREATIVE`,
`..._PLANNING` and `..._REVIEW`. Each unset alias falls back to
`CREATOROS_LITELLM_MODEL`. These aliases must already exist in the LiteLLM
gateway configuration; CreatorOS does not automatically provision model
deployments.

For agent-ready extracted evidence, use authenticated `POST /research/context`
with the same request body. This calls Brave's LLM Context endpoint and returns
extracted snippets with source URLs, titles and hostnames. It is better suited
to grounded agent research than raw search snippets, but it still does not
return complete page copies. Brave requires an active Search API plan and a
server-side API key; check its current plan and billing terms before enabling it.


## Protected preview deployment (Render)

The Render Blueprint is configured as a protected preview, not a production media host.

Required setup:
1. Connect this GitHub repository to Render and create the Blueprint from render.yaml.
2. The Blueprint provisions a free Render Postgres database and wires its connection string automatically. Its free database expires after 30 days; upgrade it before expiry to retain data. Standard postgres:// and postgresql:// URLs are converted to the asyncpg SQLAlchemy driver.
3. Render generates CREATOROS_API_KEY for the owner. Keep it private; enter it in Tool Library → CreatorOS admin API key. The browser keeps it in memory only.
4. Keep provider credentials out of the repository and configure them only as Render environment secrets after selecting providers.

Production/staging API routes require X-CreatorOS-Key. Only the dashboard shell, static files and health endpoint are public. Development mode remains unauthenticated for local testing; never deploy with CREATOROS_ENVIRONMENT=development.

Free-tier limitations: Render free web services sleep after 15 minutes without inbound traffic and take about a minute to wake. The included free Postgres database expires after 30 days and must be upgraded before expiry to retain data. The configured /tmp/creatoros-media directory is ephemeral, so generated/imported media is not durable across restarts or deploys. The Blueprint does not provision object storage or authorize paid provider calls. A durable media store (S3-compatible object storage) and durable worker/queue are required before enabling regular paid media production.


## Parallel specialist teams

CreatorOS now models production departments as a dependency graph and executes up to six independent READY planning tasks concurrently in the Temporal worker, with separate per-task review gates. See [Parallel specialist-team orchestration](docs/PARALLEL_SPECIALIST_TEAMS.md) for team responsibilities, dependencies, connector strategy and current implementation boundaries. External media/editor connectors still require account credentials, capability checks and end-to-end validation.
