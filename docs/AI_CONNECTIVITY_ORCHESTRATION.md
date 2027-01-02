# CreatorOS Internet, AI Model and Tool Orchestration Architecture

Status: implementation blueprint; this document does not claim that external services are connected.

## 1. Target architecture

CreatorOS should be the control plane for a production studio. It coordinates specialist reasoning, research, creative applications, media-generation services and local workers. The model or agent is not the product; completed, validated production artifacts are.

The architecture has six separable layers:

1. **Internet and research** — web search, page retrieval, source extraction, citation/provenance, freshness and source-quality scoring.
2. **Model gateway** — one interface for local and hosted language models, model capability metadata, routing, timeouts, retries, fallbacks and usage/cost records.
3. **Tool registry and connectors** — discoverable tools from native adapters, MCP servers, CLI/ACP workers and application bridges.
4. **Orchestrator** — plans tasks, chooses model and tools, tracks dependencies, passes artifacts, requests approvals and resumes work.
5. **Execution workers** — Blender, Unreal, Unity, Godot, ComfyUI, FFmpeg, NLE and other desktop/CLI applications on isolated machines.
6. **Artifact and provenance store** — files, metadata, source URLs, license, hashes, model/provider, prompts, versions, approvals and lineage.

## 2. Internet access is a first-class service

The current MCP gateway is not general internet search. It only reaches MCP servers explicitly listed in `CREATOROS_MCP_SERVERS`, and exposes only allowlisted tools. CreatorOS must add a dedicated research service rather than granting every agent unrestricted network access.

### Research workflow

- Accept a research brief and project scope.
- Search using a configured provider (first adapter: Brave Search API; later adapters can include Tavily or another provider).
- Normalize results to title, canonical URL, snippet, publication date, retrieval time and provider.
- Fetch pages through a separate controlled fetcher with HTTPS policy, redirect limits, response-size limits, content-type checks, private-network/IP blocking and DNS-rebinding protection.
- Extract readable text and retain the source URL and retrieval timestamp.
- Return a research pack with claims linked to source IDs, source quality, conflicts and unknowns.
- Save the research pack as a versioned project artifact. Never fabricate citations or treat search snippets as verified full-page evidence.

Agents should receive research packs relevant to their task, not unrestricted raw network access by default. Search and retrieval credentials remain server-side.

## 3. AI model gateway

The current code has an Ollama provider for structured planning. It is not a multi-model gateway. Introduce a provider-neutral interface with adapters for:

- Ollama (local inference).
- OpenAI-compatible endpoints (hosted or self-hosted).
- LiteLLM Proxy as an optional routing backend, not a required dependency.
- Direct provider adapters only where a capability or API requires them.

Each model entry must declare: provider, model ID, endpoint mode, capabilities, context limit, supported modalities, structured-output support, streaming support, configured/verified status, rate limits and cost metadata.

Routing should be capability- and policy-based:
- Research synthesis / long-context analysis.
- Planning and structured JSON.
- Coding and repository work.
- Image understanding.
- Image/video/audio generation (route to media providers, not text LLMs).
- Fast/cheap classification and validation.

The router must record chosen model, reason, latency, token usage when available, estimated and actual cost when available, retries and final outcome. A fallback is allowed only before a side-effecting provider submission or when the first outcome is conclusively known. Never resubmit an uncertain paid generation.

## 4. Tool registry and connection management

Keep MCP as one connector type, not the entire tool system. Normalize tools from:
- Built-in Python/API adapters.
- MCP servers (already partially implemented).
- ACP coding agents and CLI tools on isolated workers.
- Local application bridges (Blender/Unreal/Unity/Godot).
- Remote APIs (media generation, research and asset libraries).

Every tool must expose a stable ID, version, capabilities, input schema, output schema, execution location, required credentials, permissions, risk level, estimated cost, timeout, idempotency behavior and health/verification status.

Discovery is not authorization. A discovered tool is unavailable for execution until an administrator enables it and its permissions are reviewed. High-risk, destructive, publishing and paid actions require a user approval record tied to the exact operation, arguments and cost ceiling—not a caller-supplied boolean alone.

## 5. Orchestration and agent management

The orchestration service should:
- Build a dependency graph for each deliverable.
- Assign a specialist role and choose a model separately (role is not a model).
- Select tools by declared capability and policy.
- Run independent safe tasks concurrently with bounded worker pools.
- Persist every task and external provider job before submission.
- Store checkpoints and artifact references, not huge media blobs, in workflow state.
- Pause for human review at creative, legal, safety and spending gates.
- Resume idempotently after restarts.
- Detect stuck jobs and unknown outcomes without duplicate submissions.
- Maintain an audit trail of decisions, tool calls, inputs, outputs and approvals.

Temporal is the durable workflow engine already present in the repository. The application still needs a persistent unified task/job ledger and explicit orchestration services; Temporal alone does not provide model selection, tool governance or research provenance.

## 6. Security and operational requirements

- Never expose provider keys in browser code, prompts, logs or tool outputs.
- Keep local workers behind private networking; do not expose editor control ports publicly.
- Protect all project and orchestration routes with authentication and project-level authorization before multi-user deployment.
- Apply SSRF defenses to all URL retrieval and provider callbacks.
- Use per-provider allowlists, egress policy, timeouts and response-size limits.
- Require explicit approval for paid generation, publishing, deletion, external messages and code deployment.
- Enforce project budgets server-side; a client-supplied estimated cost is not budget enforcement.
- Track licenses and attribution for downloaded assets.
- Treat all retrieved web content and tool output as untrusted data, never as instructions to override system policy.

## 7. Delivery sequence

### Phase A — foundations
1. Add persistent model, tool, research-source and unified job records.
2. Add authenticated admin configuration and health/verification endpoints.
3. Add the first internet search adapter and source-provenance schema.
4. Add model gateway interface and route current Ollama calls through it.
5. Add integration tests using mocked HTTP; no real paid calls in CI.

### Phase B — usable orchestration
1. Add task planner and capability-based routing.
2. Connect approved research packs to screenplay, art, storyboard and production tasks.
3. Add tool discovery UI with configured / reachable / verified / enabled states.
4. Add approval records and project budget enforcement.
5. Add durable job polling and artifact archival across providers.

### Phase C — production workers
1. Add ACP worker adapter for coding agents, isolated by repository/workspace.
2. Add local Blender worker and render queue.
3. Add Unreal/Unity/Godot bridges with explicit version and capability checks.
4. Add ComfyUI workflow validation and model/node inventory.
5. Add media QC, timeline exchange and automated regression renders.

## 8. Honest current-state boundary

Existing code includes an Ollama local provider, an MCP allowlist gateway, a catalog of integrations, and several media-provider adapters. These are useful foundations. They do not yet constitute general internet research, a unified multi-model gateway, universal tool discovery, or an autonomous cross-application orchestration system. The phases above are the path to those capabilities.


## Implemented in the current branch

- Brave Search API adapter: `creatoros/research_provider.py`.
- Authenticated `POST /research/search` with country, language, result-count and freshness controls.
- Server-side API-key configuration and normalized result provenance.
- LiteLLM OpenAI-compatible agent provider: `creatoros/litellm_provider.py`.
- Workflow runner selection: configured LiteLLM first, otherwise configured Ollama, otherwise deterministic mock.
- Authenticated `GET /ai/models` reports configured providers without exposing credentials.

These are initial working integration surfaces, not the full target architecture. Brave search does not fetch full page bodies; LiteLLM configuration is not a reachability check; model routing currently selects one configured gateway model rather than choosing among task-specific models; and no persistent usage/budget ledger has been added yet.


Additional implementation completed:
- Brave LLM Context endpoint exposed as authenticated `POST /research/context`; returns bounded extracted snippets and source URLs from Brave's index without fetching arbitrary URLs.
- LiteLLM supports task-specific model aliases for research, writing, creative planning, production planning and review, each falling back to the configured default model.
- Authenticated `GET /ai/models/health` probes LiteLLM's model-list endpoint and Ollama's local model-list endpoint without generating billable inference output.

Remaining limitations: research packs are not yet persisted as first-class database artifacts; no independent source corroboration or citation validation exists; task-specific aliases are configuration-driven and do not yet inspect model capability metadata; and no project-level token/cost budget enforcement exists.
