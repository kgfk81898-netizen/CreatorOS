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

The backend retains an authenticated diagnostic endpoint:

- `GET /maintenance/openhands/health` performs a read-only liveness check and verifies the configured `openhands_<profile>` appears in the Agent Server's `/v1/models` response.
- `POST /maintenance/openhands/dispatch` starts an approved durable Render Workflow run and requires an immutable 40-character commit SHA plus a request ID.
- `GET /maintenance/openhands/runs/{run_id}` returns authenticated Render run status and the final patch result.
- All three routes require the existing `X-CreatorOS-Key` application header.

The production dispatch path no longer sends maintenance tasks directly to the OpenAI-compatible Agent Server endpoint. The Render Workflow calls the separate SDK orchestrator at `CREATOROS_SANDBOX_ORCHESTRATOR_URL`; that service creates a fresh `DockerWorkspace`, clones the configured public repository at the requested commit, runs the SDK agent, and returns a review patch.

The legacy `CREATOROS_OPENHANDS_BASE_URL`, `CREATOROS_OPENHANDS_API_KEY`, and `CREATOROS_OPENHANDS_MODEL` settings on the web service are used only by the diagnostic health endpoint. They are not the credentials used by the new DockerWorkspace execution path. The orchestrator receives its LLM model key directly on the dedicated VM and does not pass a GitHub write token or production credentials into the agent container.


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

- `CREATOROS_SANDBOX_ORCHESTRATOR_URL` — HTTPS URL of the dedicated DockerWorkspace orchestrator.
- `CREATOROS_SANDBOX_ORCHESTRATOR_API_KEY` — bearer token for that service.

On the separate orchestrator VM:

- `CREATOROS_SANDBOX_REPOSITORY` — public HTTPS GitHub .git URL.
- `CREATOROS_OPENHANDS_IMAGE` — tested Agent Server image pinned by SHA-256 digest.
- `CREATOROS_DOCKER_NETWORK` — custom Docker network protected by VM firewall/egress controls.
- `CREATOROS_LLM_MODEL` and `CREATOROS_LLM_API_KEY` — model provider configuration.
- `CREATOROS_SANDBOX_API_KEY` — same bearer secret configured on the Render Workflow service.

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

The sandbox orchestrator itself still needs to be deployed on a dedicated
Docker host/VM and tested end-to-end. Do not set the Render dispatch variables
until that endpoint is reachable over HTTPS and its Docker/network controls
have been verified.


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

The SDK orchestrator now clones a repository checkout and exports a patch, but
it does not push a branch or open a pull request. Request de-duplication and run-state storage now persist in SQLite across
restarts; the Render Workflow checks saved state after a client timeout. The
in-process lock is still single-replica only, and a run left in running after
a host crash requires manual inspection. Before enabling routine maintenance, add durable
run-state/idempotency storage, patch artifact retention, and a separate
GitHub App broker that can create a review branch/PR without merge or deploy
permissions. Keep the GitHub token outside the agent container. Require CI
and human review before any merge.


## DockerWorkspace integration — deployment decision

The official OpenHands Docker Sandbox example uses the Python SDK's
`DockerWorkspace` context manager. The SDK process that creates the workspace
must have access to a Docker daemon; it starts the pre-built
`ghcr.io/openhands/agent-server:latest-python` container, waits for it, then
creates a `RemoteConversation` against that container. Closing the context
stops and removes the container.

The Render Workflow now calls the separate SDK orchestrator rather
than an arbitrary long-running Agent Server URL. The orchestrator creates the
documented DockerWorkspace, clones the repository at an immutable commit,
runs the agent, and exports a patch before the disposable workspace is cleaned
up. This improves the execution boundary, but Docker alone is not a complete
hostile-code boundary: the dedicated VM, Docker daemon, resource quotas,
firewall, and egress proxy must be hardened and verified before exposing the
service.

The orchestrator is code-only at this stage and is not deployed. Do not enable
real maintenance dispatch until its host controls and end-to-end behavior are
verified. The two viable deployment patterns remain:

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

This implementation is **not deployed**, but the Render Workflow code and Blueprint now call it over authenticated HTTPS and pass an immutable commit SHA plus the Render request id. It is deliberately restricted to public repositories in this first slice. Request IDs, run status, completion results, and review patches are persisted in SQLite across service restarts; the authenticated `GET /runs/{request_id}` endpoint can retrieve them after a client disconnect. Set `CREATOROS_SANDBOX_STATE_DB` to persistent VM storage. The service still requires one replica because active-run serialization is process-local. A row left in `running` after host failure is an unknown outcome and must be reconciled manually, never blindly retried. Define database backup, patch retention, and cleanup policies before production use.

The SDK's `DockerWorkspace` API does not expose all the required CPU/memory/process quotas or network egress policy as simple constructor settings. Enforce those controls at the dedicated VM, Docker daemon, and firewall/proxy layers before exposing the endpoint. Do not treat a Docker container alone as a complete hostile-code security boundary. Docker daemon access is host-level privilege for the orchestrator; the Docker socket must never be mounted inside the agent container.

Required next integration steps:
1. Deploy the orchestrator on a dedicated Linux VM with Docker Engine, a custom egress-filtered network, persistent host storage, TLS, and firewall restrictions.
2. Pin and test the exact Agent Server image digest and install the service's Python 3.12 dependencies.
3. Keep one orchestrator replica until cross-process execution locking and recovery for abandoned `running` rows are implemented.
4. Define SQLite patch retention, backup, and cleanup; add human-reviewed PR creation only through a separate narrowly scoped GitHub App broker, never passing its token into the agent.
5. Run end-to-end tests on a non-production test repository before enabling CreatorOS maintenance tasks.


### Sandbox dependency security exception and mitigation

- The OpenHands telemetry dependency `lmnr` pulls upstream `orjson` 3.13.0. The sandbox project now uses uv's `exclude-dependencies = ["orjson"]` and Trail of Bits' temporary `meteorjson[orjson]` import shim. CI verifies the shim resolves `orjson` imports to `meteorjson` and that the vulnerable upstream distribution is absent. This is temporary: Trail of Bits' announced maintenance window ends May 31, 2027; migrate away before then.
- OpenHands SDK requires Pillow. The current upstream fix for CVE-2026-137940 is pinned by exact Git commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08` (Pillow `13.1.0.dev0`) because the PyPI 13.1.0 release is scheduled for January 2, 2027. pip-audit cannot audit this VCS development build against PyPI advisories, so CI runs the upstream regression for ImageMath `INT32_MIN / -1` and `INT32_MIN % -1` directly. Replace the VCS pin with the published 13.1.0 release and rerun the full audit when available.
- The latest sandbox CI run passed the OpenHands SDK import check, meteorjson shim check, and 11 sandbox tests; pip-audit found no vulnerabilities among auditable installed packages, but reported Pillow `13.1.0.dev0` as not auditable from PyPI. The Pillow regression step is now mandatory and is being rerun after the lint corrections.
- The Agent Server container image itself still requires a separate SBOM/image scan after its exact digest is selected. Host dependency checks do not prove the container image is clean.
