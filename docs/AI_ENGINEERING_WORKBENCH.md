# External AI Engineering Workbench for CreatorOS

Status: proposed architecture and implementation plan  
Scope: use existing external AI coding tools to build and maintain CreatorOS. This is **not** a proposal to add hundreds of runtime agents to the film-production product.

## 1. Objective

Build CreatorOS with a cloud-first engineering workflow that can use multiple independent coding systems and specialist tools. If one tool reaches a quota, becomes unavailable, or is unsuitable for a task, work should move to another legitimate execution path without losing completed work or repeating risky operations.

The workbench should:
- delegate isolated engineering tasks to suitable existing tools;
- preserve the user's existing subscriptions where the tool officially supports them;
- distinguish subscription-based coding agents from model APIs;
- run changes in isolated branches/workspaces;
- verify changes with deterministic tests and independent review;
- track quotas, costs, latency, failures, and task progress;
- never merge or deploy unreviewed changes automatically.

## 2. Findings from current tool documentation

### OpenHands Agent Canvas and ACP

Agent Canvas is a strong candidate for a shared interface to multiple coding-agent harnesses. Its ACP integration can launch external CLIs such as Claude Code, Codex, and Gemini CLI. The agent server launches the CLI process; that CLI retains its own model, tools, and authentication.

Important limitations:
- the agent CLI and its credentials must exist on the backend that runs it;
- local subscription login is easiest when the backend runs on the same machine as the login;
- a clean cloud sandbox may require supported credentials or API keys to be provisioned;
- OpenHands Cloud currently documents a narrower preset set than self-hosted Agent Canvas; Pi and OpenCode are not available as OpenHands Cloud presets;
- Agent Canvas is local-first as a UI product, but its backend can be remote (VM, Docker, Modal, or managed cloud). For a mobile-first owner, a remote backend is required; a local Android-only setup is not the target.

References:
- https://docs.openhands.dev/openhands/usage/agent-canvas/overview
- https://docs.openhands.dev/openhands/usage/agent-canvas/acp-agents
- https://www.openhands.dev/product/canvas

### Separate cloud coding paths

Do not make Agent Canvas a single point of failure. Keep direct, independent paths:
- Codex Cloud / Codex task environments, when available to the account and repository.
- GitHub Copilot coding agent, when enabled for the repository/account.
- Claude Code through an officially supported CLI/ACP or CI integration.
- Gemini CLI through ACP or its supported execution environment.
- OpenHands SDK/Cloud for isolated agent execution where appropriate.

These tools have different plans, authentication models, quotas, and execution surfaces. A task dispatcher must query actual configured availability rather than assume all accounts have access.

### Model API gateway is a different layer

LiteLLM can route model API calls, retry eligible errors, fall back between configured model groups, and cool down unhealthy deployments. It does not automatically turn a ChatGPT, Claude, or Gemini subscription into generic API credit, nor can it operate a desktop coding agent merely because that model exists behind an API.

Use LiteLLM only for actual API-compatible model calls with credentials and permitted billing.

Reference:
- https://docs.litellm.ai/docs/router/learn/concepts
- https://docs.litellm.ai/docs/router/learn/reliability

### Durable orchestration

Temporal is appropriate for long-running engineering workflows: it records workflow history and resumes after worker failures. It does not itself provide coding-agent credentials, cloud machines, or test environments.

Reference:
- https://docs.temporal.io/durable-execution

## 3. Proposed architecture

```text
GitHub Issues / Project Board
          |
          v
Engineering Task Planner
          |
          v
Capability & Availability Registry
          |
          +-------------------------------+
          |                               |
          v                               v
Coding-agent execution              Model API gateway
(ACP / Codex Cloud /                 (LiteLLM for supported
Copilot agent / CI)                  API calls only)
          |                               |
          +---------------+---------------+
                          |
                          v
             Isolated workspace / branch
                          |
                          v
              Tests + static analysis
                          |
                          v
              Independent code review
                          |
                          v
                 Pull Request only
                          |
                          v
             Human approval before merge
```

### Components

1. **Task ledger**: GitHub Issues initially; each task has acceptance criteria, scope, risk, dependencies, budget ceiling, and completion evidence.
2. **Capability registry**: records each tool's task types, execution mode, authentication method, quota/availability, cost model, repository access, and limitations.
3. **Dispatcher**: selects only among genuinely configured tools that support the task. Prefer a specialized coding agent for repository edits; use model APIs for analysis, planning, or review where suitable.
4. **Execution adapter**: one adapter per tool family (ACP, Codex Cloud, GitHub Copilot agent, Claude Code CI, Gemini CLI, OpenHands SDK). Do not pretend these have one common API.
5. **Workspace isolation**: one branch/worktree or disposable cloud workspace per task. Parallel tasks must not write to the same working tree.
6. **Verification**: run project tests, lint/type checks, dependency checks, secret scanning, and relevant security analysis.
7. **Review**: a second independent tool reviews the diff against acceptance criteria. Model approval is advisory; deterministic checks and human approval remain authoritative.
8. **Durability**: persist task state and external execution IDs. Temporal may orchestrate long-running workflows once a real backend is deployed.
9. **Usage ledger**: record provider, plan/API path, quota/rate-limit response, elapsed time, estimated/actual spend where available, retries, and result.
10. **Approval gates**: paid usage above a configured limit, secret access, destructive operations, merges, and deployments require explicit authorization.

## 4. Routing and fallback rules

Fallback must be capability-aware, not merely provider-name-based.

- **Rate limit / quota exhausted**: honor provider reset information; queue until reset or route to a configured alternative.
- **Provider outage / transient 5xx**: bounded retry with exponential backoff, then another eligible provider.
- **Authentication failure**: do not retry repeatedly; mark the integration unavailable and request credential repair.
- **Unsupported capability**: route to a tool that supports the needed operation.
- **Context limit**: summarize durable task state and use a context-capable alternative; do not silently drop requirements.
- **Ambiguous submission timeout**: do not submit a duplicate write or paid job until the original task's state is reconciled.
- **No eligible provider**: pause with a clear reason; never invent access or create extra accounts to evade limits.

## 5. Security model

Coding agents can read files, run commands, modify source, and sometimes access networks. Treat them as privileged software supply-chain actors.

Required controls:
- least-privilege GitHub tokens; read-only by default;
- never expose production secrets to untrusted pull-request code;
- use `pull_request` for untrusted PR CI when possible;
- never check out and execute untrusted PR code inside a privileged `pull_request_target` workflow;
- isolate each agent workspace and avoid shared mutable credentials;
- keep API keys in backend secret storage, never in the browser or repository;
- pin third-party GitHub Actions to reviewed commit SHAs where practical;
- scan for secrets and inspect dependency changes;
- require human approval for merge and deployment.

References:
- https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target
- https://docs.github.com/en/actions/reference/security/secure-use
- https://docs.github.com/en/actions/concepts/security/script-injections

## 6. Mobile-first deployment decision

The owner primarily uses Android and does not want a Termux or local-PC prerequisite. Therefore:
- GitHub remains the control and review surface;
- first execution paths should be managed cloud coding agents that can access the repository;
- Agent Canvas should be evaluated with a remote backend, not a local-only installation;
- self-hosted VM/Agent Server is a later option if it provides measurable cost, control, or availability benefits;
- never assume a remote subscription login can be copied into a sandbox; verify each provider's supported authentication and terms.

## 7. Phased implementation

### Phase 0 — Verify access (no paid spend)
- Check repository permissions and enabled GitHub Actions.
- Verify whether Codex Cloud and Copilot coding agent are actually available for this repository/account.
- Verify Agent Canvas remote backend and current cloud-agent support.
- Record required subscriptions, API keys, and credential handling.
- Do not purchase a plan or provision paid infrastructure.

### Phase 1 — First two independent execution paths
- Choose two genuinely available cloud execution paths.
- Give each a separate, small issue with acceptance criteria.
- Run each in an isolated branch/workspace.
- Collect patch, logs, and test results.
- Have the other path independently review the diff.
- Open PRs; do not auto-merge.

### Phase 2 — Registry and dispatcher
- Define typed records for providers, capabilities, auth modes, quotas, health, cost, and adapters.
- Add task-to-capability matching and explicit fallback policy.
- Persist provider run IDs and task state.
- Add usage accounting and budget ceilings.

### Phase 3 — Durable automation
- Add Temporal only when a reachable service and worker are deployed.
- Add GitHub event/webhook triggers and resumable task orchestration.
- Add concurrency limits, fair scheduling, and cancellation.

### Phase 4 — Expand tools by measured value
- Add tools only when they improve quality, coverage, latency, or cost.
- Benchmark on CreatorOS's own real tasks (bug fixes, test additions, provider integration, documentation), not generic leaderboard claims alone.

## 8. Acceptance criteria for the first milestone

- At least two distinct execution paths have been verified as usable.
- Each performs a separate task on an isolated branch/workspace.
- Both produce inspectable diffs and logs.
- CI tests run on each PR.
- An independent review identifies or clears issues.
- No secrets are exposed to the agents unnecessarily.
- No paid service or cloud resource is activated without explicit budget approval.
- A usage and failure record exists for each run.

## 9. Explicit non-goals

- Do not build 1,000 internal CreatorOS production agents.
- Do not claim all coding subscriptions can be pooled through LiteLLM.
- Do not evade provider limits with account rotation.
- Do not merge or deploy autonomously.
- Do not claim integrations are live until an actual run proves them.
- Do not build a large custom orchestration platform before testing existing cloud tools.

## 10. Current status

This document is an architecture proposal. It does not mean Codex Cloud, Copilot coding agent, Claude Code, Gemini CLI, Agent Canvas, or Temporal have been authenticated or deployed for this repository. Each integration must be verified in the actual account and execution environment before it is marked active.
