# CreatorOS sandbox orchestrator

This is a separate service for a **dedicated Linux VM with Docker Engine**. It is not deployed by the current Render Blueprint and must not run inside the existing Render Workflow container.

## What it does

- Accepts a single explicitly approved maintenance task and immutable 40-character commit SHA.
- Clones the configured public GitHub repository into a new OpenHands `DockerWorkspace`.
- Runs the OpenHands SDK agent in that disposable workspace.
- Returns the base commit, changed-file list, review patch, and conversation ID.
- Does not push branches, create PRs, merge, deploy, or receive a GitHub write token.
- Destroys the per-run workspace when the SDK context exits.

The implementation follows the current OpenHands SDK DockerWorkspace / Conversation pattern. The SDK host needs access to Docker Engine; Render Workflow should call this service over authenticated HTTPS.

## Runtime requirements

- Linux VM dedicated to this service; Python 3.12+.
- Pillow source-build prerequisites while the fixed upstream commit is used: `libjpeg-dev` and `zlib1g-dev` (install with the distribution package manager).
- Docker Engine installed and available to the service account.
- A **custom Docker network** named by `CREATOROS_DOCKER_NETWORK`, attached to an egress firewall/proxy policy. Do not use Docker's `bridge`, `host`, or `none` network directly.
- Restrict VM-level CPU, memory, disk, process count, and outbound traffic. The SDK's DockerWorkspace does not itself expose all required resource-limit controls; enforce these at the VM/daemon/network layer.
- TLS reverse proxy and firewall allowing only the Render Workflow caller.
- Pin the Agent Server image by digest, never `:latest`.

## Environment

```env
CREATOROS_SANDBOX_API_KEY=<long-random-secret>
CREATOROS_SANDBOX_REPOSITORY=https://github.com/kgfk81898-netizen/CreatorOS.git
CREATOROS_OPENHANDS_IMAGE=ghcr.io/openhands/agent-server:<tested-tag>@sha256:<digest>
CREATOROS_DOCKER_NETWORK=<dedicated-egress-filtered-network>
CREATOROS_LLM_MODEL=<supported-model-id>
CREATOROS_LLM_API_KEY=<model-provider-key>
CREATOROS_SANDBOX_STATE_DB=/var/lib/creatoros-sandbox/runs.sqlite3
```

Do not place GitHub tokens, Render keys, CreatorOS production secrets, provider-generation keys, or user media in this service or agent container. The configured repository must be public because this first implementation intentionally has no clone credential path.

## Run

```bash
python -m pip install --upgrade uv
uv sync --project sandbox_orchestrator --group dev
uv run --project sandbox_orchestrator python sandbox_orchestrator/main.py
```

Expose only through an HTTPS reverse proxy. `GET /health` checks configuration. `POST /runs` requires `Authorization: Bearer <CREATOROS_SANDBOX_API_KEY>` and JSON with `prompt`, `approved: true`, `commit_sha`, and a unique `request_id`. `GET /runs/{request_id}` returns the persisted status and result (including the review patch) using the same bearer authentication. Set `CREATOROS_SANDBOX_STATE_DB` to a path on persistent VM storage; the default is `/var/lib/creatoros-sandbox/runs.sqlite3`. Protect this database as sensitive project data and back it up/rotate it according to your retention policy.

## Dependency security status

The dependency environment uses uv's `exclude-dependencies = ["orjson"]` plus the temporary `meteorjson[orjson]` compatibility shim because the OpenHands telemetry dependency `lmnr` pulls in vulnerable upstream `orjson`. Trail of Bits currently commits to maintaining meteorjson only through May 31, 2027, so this is a temporary bridge, not a permanent dependency choice. Migrate away from it before that date.

As of January 1, 2027, Pillow 13.0.0 is affected by CVE-2026-137940. The orchestrator now pins Pillow to the official upstream fix commit `f1d7ae17507a9131ee5f7599dd045a6ef4d40e08` (version `13.1.0.dev0`) until the scheduled 13.1.0 PyPI release on January 2, 2027. Because this development build is not on PyPI, pip-audit reports it as not auditable rather than as a clean PyPI package. CI therefore runs the exact upstream ImageMath regression for `INT32_MIN / -1` and `% -1` against the built wheel. Replace this source pin with the published 13.1.0 release as soon as it is available, then rerun the full audit. The vulnerability concerns a crash in ImageMath integer division/modulo for crafted mode-I images.

## Current limits — do not mistake this for production-ready isolation

- This is a first working integration slice, not a complete hardened multi-tenant sandbox platform.
- The DockerWorkspace container is disposable, but the SDK API does not set per-container CPU/memory quotas or an egress allowlist. The VM, Docker daemon, and firewall must enforce them before exposing this endpoint.
- SQLite now persists request IDs, run status, completion results, and review patches across service restarts. Duplicate request IDs are rejected even after a restart. Keep the service on one replica: the in-process lock serializes execution only within that process, and multi-replica coordination is not implemented.
- Only public repositories are supported. No GitHub credential is passed to the agent.
- The Render Workflow now forwards approved tasks to this service with an immutable commit SHA and request ID. The patch is returned for review; it is not automatically pushed or opened as a PR.
- A timed-out client must not resubmit blindly. Query `GET /runs/{request_id}` first. A row left in `running` after a host crash is an unknown outcome; inspect host logs and Docker containers before manual recovery. No automatic retry is performed.
- Run the service on a VM isolated from production workloads. Docker daemon access is effectively host-level privilege; never mount the Docker socket into the agent container.
