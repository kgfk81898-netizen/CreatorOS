# CreatorOS autonomous maintenance — phase 1

## What this phase does

The `CreatorOS Autonomous Maintenance` workflow runs on an hourly schedule
(at minute 17), on pushes to the maintenance branch or `main`, on pull
requests targeting `main`, and manually.

It performs three bounded checks:

1. Runs the existing pytest suite.
2. Audits the declared Python requirements with `pip-audit`.
3. Reports static-analysis findings from Ruff.

It publishes the text/JSON evidence as a short-lived GitHub Actions artifact
and writes a summary to the workflow run. The workflow has read-only repository
permissions and no provider credentials. It cannot change repository files,
create commits or pull requests, spend provider credits, or deploy.

## Current repository gaps discovered during review

- The existing Render deployment had only a web service and no Temporal worker.
  This branch adds a separate Render Workflow service for maintenance, but does
  not yet provision the Temporal production worker.
- `creatoros/temporal_worker.py` exists, but it must be started as a separate
  process and connect to a reachable Temporal service.
- The Temporal workflow currently orchestrates production tasks, not software
  maintenance or tool discovery.
- `creatoros/runner.py` defaults to `MockProvider` unless an Ollama endpoint
  is configured. This means the default project workflow is not a live
  autonomous coding agent.
- Existing CI runs pytest on push and pull requests; it did not include a
  scheduled dependency/static-analysis audit.
- `render.yaml` currently declares a free web service and no worker. Adding a
  persistent worker or hosted agent runtime may change hosting cost; no such
  service is provisioned in this phase.

## Safe target architecture

Separate the maintenance system from film-production agents:

- **Discovery:** curated source list and scheduled checks of official API/docs,
  model deprecations, changelogs, licenses, and pricing.
- **Evaluation:** capability fit, API maturity, license, security posture,
  data residency, language support, latency, and estimated cost.
- **Integration sandbox:** isolated short-lived workspace with no production
  secrets, no access to user media by default, network allowlist, CPU/memory
  limits, and timeouts.
- **Verification:** unit/integration tests, provider contract tests, static
  analysis, dependency audit, SBOM, and license checks.
- **Repair proposals:** coding agent may create a patch in the sandbox and
  rerun tests. Keep the patch as an artifact for review; do not self-merge.
- **Release gate:** a human approves credentials, paid usage, PR merge, and
  production deployment.
- **Observability:** immutable run history, tool/provider health, test results,
  cost estimates, approvals, and rollback references.

## Additional building blocks for the film/game production roadmap

| Component | Intended role | Evidence / caveat |
|---|---|---|
| OpenHands Software Agent SDK + Automation Server | Scheduled/event-driven coding agent in an isolated workspace | Agent execution and automation are separate services; requires runtime deployment and model credentials. |
| Temporal Python SDK | Durable maintenance workflows, retries, schedules, run history | The repository already depends on `temporalio`, but no worker service is declared in Render. |
| ComfyUI API + MCP | Image/video/audio/3D workflows and tool discovery | Keep cloud credit usage behind per-job user approval. |
| OpenTimelineIO | Editorial timeline interchange and export | Stores editorial structure and references media; it is not a renderer. |
| ElevenLabs Forced Alignment | Word/phrase timing for subtitles | Check language/model support and provider pricing before enabling. |
| Meshy API v2 | 3D model, texture, and animation tasks | Monitor deprecations: the official docs list imminent model retirements; select supported models dynamically rather than hard-coding retired IDs. |

## Phased activation plan

### Phase 1 — read-only maintenance (proposed in PR #23)

- Hourly tests and dependency/static-analysis reports against the active Render branch.
- Read-only GitHub permissions; no repository write token, agent key, provider key, or deploy permission.

### Phase 2 — safe repair proposals (adapter and workflow code proposed in PR #22)

- The OpenHands adapter and durable Render Workflow are implemented in the branch.
- The separately deployed, authenticated coding-agent runtime still requires
  infrastructure and budget approval.
- Give it a disposable workspace and a short-lived GitHub App token scoped to
  a dedicated branch.
- Permit patch generation and tests only; require human approval before PR
  creation, merge, or deployment.

### Phase 3 — tool catalog and provider health

- Add a versioned provider catalog with capabilities, official docs, auth
  requirements, regions, pricing URL, license, deprecation date, health state,
  and fallback mapping.
- Run inexpensive metadata/health checks hourly; run expensive model probes
  only on demand and after explicit credit approval.
- Do not auto-install arbitrary MCP servers or custom nodes. Require
  provenance, pinned versions, sandbox tests, and license/security review.

### Phase 4 — controlled self-improvement

- Agent may propose a replacement provider or code repair.
- Canary tests in isolated staging.
- Human approval for new credentials, paid calls, merge, and production
  rollout.
- Automatic rollback only for a pre-approved release policy with verified
  health signals and a known-good artifact.

## Operational constraints

- GitHub scheduled workflows run from the default branch and may be delayed.
  A separate scheduler change (PR #23) adds the default-branch schedule and
  explicitly checks out `work/production-hardening-2027-01`; the workflow in
  this production branch handles push-triggered checks. The schedule uses
  minute 17 to avoid the top of the hour.
- No claim of 24/7 execution: a schedule starts a bounded job and exits.
- The agent runtime must be separately hosted and monitored for continuous
  availability.
- Never pass untrusted repository text or provider output directly as shell
  commands. Treat external docs, MCP descriptions, model cards, and generated
  patches as untrusted input.
- Block SSRF/private network access for any URL-fetching integration.
- Generate an SBOM and pin CI actions/dependencies before granting write
  permissions.


## OpenHands adapter added in the maintenance branch

The branch now includes an authenticated OpenHands Agent Server adapter:

- `GET /maintenance/openhands/health` performs a read-only liveness check and verifies the configured `openhands_<profile>` appears in the Agent Server's `/v1/models` response.
- `POST /maintenance/openhands/dispatch` starts an approved durable Render Workflow run.
- `GET /maintenance/openhands/runs/{run_id}` returns authenticated run status, result, and failure details.
- Both routes require the existing `X-CreatorOS-Key` application header.
- Task execution requires `approved: true`, a configured backend API key,
  an HTTPS endpoint (HTTP only for localhost), and an OpenHands profile name
  such as `openhands_maintenance`.
- Requests are not automatically retried after timeouts because the remote
  agent may still be running.
- The adapter asks the agent to work only in its assigned isolated workspace
  and prohibits deployments, merges, production credentials, and paid calls.

Required backend environment settings:

- `CREATOROS_OPENHANDS_BASE_URL`
- `CREATOROS_OPENHANDS_API_KEY`
- `CREATOROS_OPENHANDS_MODEL` (must match a configured OpenHands profile)

This is an integration adapter, not a deployed agent runtime. It will return
a configuration/connection error until a separately hosted and secured
OpenHands Agent Server has been provisioned and a model profile configured.
Do not expose the Agent Server publicly without authentication, TLS, firewall
restrictions, and Docker-isolated per-task workspaces.

The OpenHands OpenAI-compatible gateway requires an LLM profile to be created
on the Agent Server before dispatch. The configured model ID must be
`openhands_<profile_name>` and must appear in `GET /v1/models`. The
`CREATOROS_OPENHANDS_API_KEY` is the Agent Server **session API key** used
for bearer authentication; it is not the LLM provider API key. The model
provider credential belongs inside the Agent Server's protected LLM profile.
Configure `OH_SESSION_API_KEYS_0` and a stable `OH_SECRET_KEY` on the Agent
Server; without session keys the native server remains unauthenticated.

The Chat Completions response may include
`X-OpenHands-ServerConversation-ID`. CreatorOS preserves it as
`conversation_id` in the completed workflow result for trace correlation and
possible follow-up work. The Agent Server's own conversation persistence
policy still applies; the OpenAI Responses `store: false` flag would not
disable that underlying persistence.


## Durable execution through Render Workflows

A Render Workflow definition now lives in `maintenance_workflows/main.py`.
The Blueprint declares a separate `creatoros-maintenance` workflow service
with its own root directory and SDK dependency. It is intentionally separate
from the existing web service.

The flow dispatches one approved OpenHands maintenance task through a Render
Workflow run. It uses a task with zero automatic retries because an agent
request can have side effects and a timeout does not prove the remote agent
stopped. Render Workflows persist flow-step results and can replay interrupted
flows; each task runs on its own provisioned instance.

### Required configuration before enabling dispatch

On the Render Workflow service:

- `CREATOROS_OPENHANDS_BASE_URL` — HTTPS URL of the secured OpenHands Agent Server. Either the server root or the OpenAI-compatible base URL ending in `/v1` is accepted; CreatorOS normalizes the suffix.
- `CREATOROS_OPENHANDS_API_KEY` — session key for that server.
- `CREATOROS_OPENHANDS_MODEL` — configured profile, e.g. `openhands_maintenance`.

On the CreatorOS web service:

- `CREATOROS_RENDER_API_KEY` — Render API key with only the permissions required to start workflow runs.
- `CREATOROS_RENDER_WORKFLOW_SLUG` — `creatoros-maintenance/creatoros_maintenance`.

The API route `POST /maintenance/openhands/dispatch` requires the existing
CreatorOS API key, `approved: true`, and a caller-provided `request_id` used
as Render's idempotency key. It returns the Render run ID instead of waiting
for the agent to finish. Poll `GET /maintenance/openhands/runs/{run_id}` to
retrieve the current state and final result.

### Deployment and cost boundary

The repository change only declares the Workflow in the Blueprint. It has
not been applied to the Render account. The account currently shows one
CreatorOS web service and no existing Render Workflows. The workflow service
is only proposed in this branch and has not been provisioned. Review the Blueprint
plan before approving it. Render Workflows bill for compute while runs execute
and temporary retention of run inputs/outputs; the Flex plan has no idle
compute charge, but runs and retained data are not free.

The OpenHands Agent Server itself still needs a separately secured deployment
with Docker-isolated workspaces. Do not set the CreatorOS dispatch variables
until that endpoint is reachable and its model profile is configured.


## Branch and PR layout

- The production integration is proposed in PR #22, targeting the Render
  Blueprint's active branch `work/production-hardening-2027-01`.
- Hourly scheduling is proposed separately in PR #23 targeting `main`,
  because GitHub only runs scheduled workflows from the repository's default
  branch. That scheduler checks out the active Render branch explicitly.
- Neither PR has been merged. The Render Blueprint has not been synced, and no
  new workflow resource or OpenHands server has been created.


## Latest automated audit snapshot

The latest PR maintenance run completed with 129 passing tests and zero known
vulnerabilities across 64 audited packages. Ruff reported 96 findings across
the full existing repository; the newly added OpenHands provider, workflow,
and related tests had no Ruff findings. The report is retained as a GitHub
Actions artifact for 14 days.


## Remaining runtime integration gap

The OpenHands adapter currently sends a task to the configured agent profile
and returns the final text response. It does not yet transfer a repository
checkout, apply a patch to CreatorOS, push a branch, or open a pull request.
Before calling this an autonomous code-repair loop, provision a secured
OpenHands workspace with the intended repository mounted/cloned and a narrowly
scoped GitHub App/MCP integration that can create branches and pull requests
but cannot merge or deploy. Keep production credentials outside the agent
workspace. Require CI and human review before any merge.


## DockerWorkspace integration — deployment decision

The official OpenHands Docker Sandbox example uses the Python SDK's
`DockerWorkspace` context manager. The SDK process that creates the workspace
must have access to a Docker daemon; it starts the pre-built
`ghcr.io/openhands/agent-server:latest-python` container, waits for it, then
creates a `RemoteConversation` against that container. Closing the context
stops and removes the container.

This is **not the same deployment topology** as pointing CreatorOS at an
arbitrary long-running Agent Server URL. The current Render Workflow task
calls the OpenAI-compatible endpoint; it does not create or verify a
`DockerWorkspace`, mount a repository, or prove that the remote server is
isolated. A system prompt asking the agent to use an isolated workspace is not
a security boundary.

Therefore do not enable autonomous repository modification on the current
integration until the runtime is changed to one of these verified patterns:

1. **Dedicated Docker host / VM (recommended for self-hosting):** run a small
   authenticated OpenHands SDK orchestrator on a dedicated VM with Docker
   Engine. For every approved job it creates a fresh `DockerWorkspace` using
   a pinned agent-server image digest, checks the workspace, clones only the
   target repository into that disposable workspace, runs the agent, exports
   a patch and test report, then destroys the container. The Render Workflow
   calls this orchestrator over authenticated HTTPS. The Docker host must not
   mount production secrets or the host Docker socket into the agent
   container; use resource limits, restricted egress, non-root execution,
   and explicit repository credentials scoped to one branch.
2. **Managed sandbox backend:** use a supported managed OpenHands sandbox
   service (or another isolated per-task execution backend) and verify its
   sandbox lifecycle and repository integration before enabling write
   operations.

Do not attempt to run nested Docker from the existing Render Python Workflow
service unless the selected Render runtime explicitly supports a secured
Docker daemon connection. The current Blueprint does not configure one.

For the SDK-managed Docker path, use the documented `DockerWorkspace` plus
`Conversation` / `RemoteConversation` pattern. The pre-built image includes
the Agent Server and execution tools. Do not assume it includes VS Code, VNC,
or editor ports; those are optional image/deployment features. Pin a tested
image version or digest rather than deploying `:latest` in production.

This is an architectural prerequisite, not a claim that the Docker host,
sandbox, repository clone, or patch-export pipeline has already been deployed.


## Sandbox orchestrator implementation status

A first standalone implementation now exists under `sandbox_orchestrator/`:

- `POST /runs` requires a bearer token, `approved: true`, and a 40-character immutable commit SHA.
- It validates that the source is a public HTTPS GitHub repository, requires an Agent Server image pinned by digest, and rejects Docker's default `bridge`, `host`, and `none` network names.
- It creates a fresh SDK `DockerWorkspace`, clones the repository at the requested commit, runs an OpenHands SDK conversation, exports a review patch, and closes the workspace.
- The agent is given a bounded SDK run budget (USD 1.00) and 30-iteration ceiling.
- The service has no GitHub write credential and does not push, create PRs, merge, or deploy.
- A separate Python 3.12 CI job now tests the service's security gates, audits its isolated dependencies, and lints the service.

This implementation is **not deployed**, but the Render Workflow code and Blueprint now call it over authenticated HTTPS and pass an immutable commit SHA plus the Render request id. It is deliberately restricted to public repositories in this first slice. Duplicate request IDs are blocked in memory, but run state is not persisted across service restarts; it must run as a single replica until durable idempotency/run-state storage is added. A client timeout is an unknown outcome and must not be blindly retried.

The SDK's `DockerWorkspace` API does not expose all the required CPU/memory/process quotas or network egress policy as simple constructor settings. Enforce those controls at the dedicated VM, Docker daemon, and firewall/proxy layers before exposing the endpoint. Do not treat a Docker container alone as a complete hostile-code security boundary. Docker daemon access is host-level privilege for the orchestrator; the Docker socket must never be mounted inside the agent container.

Required next integration steps:
1. Deploy the orchestrator on a dedicated Linux VM with Docker Engine, a custom egress-filtered network, persistent host storage, TLS, and firewall restrictions.
2. Pin and test the exact Agent Server image digest and install the service's Python 3.12 dependencies.
3. Replace the current in-memory duplicate guard with durable idempotency and run-state storage before using multiple replicas or automatic retries.
4. Add patch artifact retention and human-reviewed PR creation through a separate narrowly scoped GitHub App broker; never pass its token into the agent.
5. Run end-to-end tests on a non-production test repository before enabling CreatorOS maintenance tasks.
