# CreatorOS External AI Engineering Workbench

**Status:** Architecture proposal
**Purpose:** Use existing external AI coding agents and developer tools to build CreatorOS itself. This is not a proposal to add hundreds of runtime agents to the film-production product.

## Executive decision

Use a GitHub-first, cloud-first engineering workflow as the initial operating system. Treat GitHub Issues as the task ledger, isolated cloud coding-agent sessions as execution workers, pull requests as the change boundary, and CI plus independent review as acceptance gates.

Evaluate OpenHands Agent Canvas / OpenHands Cloud as an optional multi-harness cockpit after the GitHub-native path is proven. Do not make a local desktop install or self-hosted VM a prerequisite.

## Why this is the right starting point

### 1. GitHub Copilot cloud is the mobile-first entry point

GitHub documents Copilot cloud sessions from GitHub.com and GitHub Mobile, running in isolated GitHub-hosted cloud sandboxes. Sessions can be resumed across supported clients. Its third-party coding-agent feature supports partner agents alongside Copilot and returns work through pull requests.

GitHub's third-party agent documentation identifies Anthropic Claude coding agent and OpenAI Codex coding agent as partner options (public preview in the current documentation). These agents can be selected for repository tasks, with changes reviewed through the same GitHub PR workflow. Partner agents consume GitHub Actions compute and AI credits; this is not unlimited or free compute.

References:
- https://docs.github.com/en/copilot/concepts/agent-capabilities/about-agents/about-third-party-coding-agents
- https://docs.github.com/en/copilot/concepts/agent-capabilities/about-agents/agent-apps
- https://docs.github.com/en/copilot/how-tos/use-copilot-agents/cloud-agent/use-cloud-agent-on-github
- https://github.blog/changelog/2026-09-30-work-from-anywhere-with-a-new-connected-copilot-cloud-experience/

### 2. Codex Cloud is a separate direct execution path

Codex Cloud runs tasks on OpenAI-managed computers in isolated workspaces. Once a project environment is prepared and published on web or desktop, tasks can be started and continued from mobile. Each task has its own workspace; important changes should be committed because a new task does not inherit another task's uncommitted files. The documented saved VM recovery window is up to seven days after the last task turn or resume.

References:
- https://help.openai.com/en/articles/20001545-using-codex-cloud
- https://learn.chatgpt.com/docs/environments/cloud-environments

### 3. OpenHands Agent Canvas / ACP is a useful optional integration layer

Agent Canvas can connect to external coding-agent harnesses through ACP, including Claude Code, Codex, and Gemini CLI. ACP is JSON-RPC over stdio for local subprocess agents; the selected Agent Server must actually have the CLI and the correct login or API credentials.

Deployment caveats:
- Agent Canvas is local-first and its desktop app currently targets macOS, Linux, and Windows.
- A remote VM or OpenHands Cloud can host the Agent Server.
- OpenHands Cloud supports Claude Code, Codex, and Gemini CLI presets; Pi and OpenCode are documented as local/self-hosted only.
- A clean cloud sandbox does not automatically inherit a developer's local subscription login; cloud execution needs credentials available to that backend.

Therefore Agent Canvas is not the first mobile-only dependency. It is an integration candidate for a later hosted engineering workbench.

References:
- https://www.openhands.dev/product/canvas
- https://docs.openhands.dev/openhands/usage/agent-canvas/acp-agents
- https://docs.openhands.dev/overview/introduction
- https://agentclientprotocol.com/get-started/introduction

### 4. LiteLLM and Temporal solve different problems

- LiteLLM is for model API traffic: provider routing, retry/fallback policies, cooldowns and spend controls where supported.
- Temporal is for durable orchestration: persist workflow progress, retry transient failures with backoff, and resume after worker failures.
- Neither tool converts a consumer coding subscription into a generic API balance or grants permission to use another vendor's CLI.

References:
- https://docs.litellm.ai/docs/router/learn/reliability
- https://docs.litellm.ai/docs/proxy/ai_tool_budgets
- https://docs.temporal.io/durable-execution

## Target architecture

```text
Human owner (Android / web)
        |
        v
GitHub Issues + Project board (task ledger)
        |
        +----------------------+----------------------+
        |                      |                      |
        v                      v                      v
Copilot cloud             Codex Cloud          OpenHands Cloud /
+ partner agents          direct tasks         Agent Canvas + ACP
        |                      |                      |
        +----------------------+----------------------+
                               |
                               v
                 isolated branch / cloud workspace
                               |
                               v
                   GitHub Pull Request (never main)
                               |
              +----------------+----------------+
              |                |                |
              v                v                v
           CI tests        security scan    independent review
              |                |                |
              +----------------+----------------+
                               |
                               v
                     human approval to merge
```

## Engineering task contract

Every task must have:
- unique task ID and linked GitHub issue;
- one bounded objective;
- explicit acceptance criteria and relevant tests;
- allowed repository paths and prohibited actions;
- dependency list and expected base commit;
- provider/tool selected and reason;
- usage estimate or hard budget cap when known;
- state: queued, assigned, running, blocked, review, accepted, rejected;
- branch, PR, commit SHAs, test logs and reviewer findings;
- idempotency key to prevent duplicate work after ambiguous timeouts.

Do not run two agents against the same branch or overlapping files simultaneously. Parallelize independent tasks only.

## Routing policy

1. Classify the task: repository research, implementation, tests, security, documentation, UI, or architecture.
2. Select only tools with a verified capability for that task and a working authorized execution path.
3. Prefer included subscription/plan entitlements where the provider officially supports them; otherwise show API/credit costs before paid execution.
4. If a provider returns a definite quota/rate-limit error, queue until reset or dispatch to a verified alternative.
5. If a submission times out after it may have been accepted, inspect task/PR state before retrying. Never create duplicate paid or write operations blindly.
6. Retry only the failed task slice; preserve completed work and artifacts.
7. Keep provider-specific usage separate. Do not imply quotas are pooled across vendors.

## Security and governance

- No secrets in prompts, issues, commits, browser code, or public logs.
- Give agents least-privilege GitHub permissions.
- Use isolated workspaces and branch protections.
- Treat issue text, PR comments, repository files, and external web content as untrusted input; protect against prompt injection.
- Do not permit agents to merge to main, change repository security settings, add unknown GitHub Apps, publish releases, or incur paid spend without explicit approval.
- Run tests and dependency/security checks independently of the agent.
- Require a human to approve every merge during the initial rollout.

## Phased implementation

### Phase 0 — Confirm actual access (no code changes)
1. Verify the repository is enabled for GitHub Copilot cloud.
2. Verify whether Anthropic Claude and OpenAI Codex partner agents are enabled in GitHub Copilot settings.
3. Verify Codex Cloud can access the repository and prepare/publish its environment.
4. Record plan eligibility, quota/credit implications and any missing permissions.
5. Do not purchase a plan or API credits automatically.

### Phase 1 — First dual-agent proof
1. Create two small, non-overlapping issues (one documentation/test task, one isolated bug or test improvement).
2. Run one task through GitHub Copilot cloud (and a partner agent if enabled).
3. Run the other through Codex Cloud.
4. Require each to create a separate branch and PR.
5. Run CI and request independent review.
6. Compare completion, correctness, rework, latency, and known usage costs.

### Phase 2 — Provider/tool registry
Create a versioned registry of tools, not a fabricated count of agents. Fields:
- tool ID, vendor, category, execution surface, supported task types;
- access mode (subscription CLI, API key, hosted agent, GitHub App);
- official auth method and eligible plans;
- quota/billing model and verified cost source;
- supported platforms (including Android/web);
- workspace isolation and repository permissions;
- fallback alternatives, last health check and evidence URL.

### Phase 3 — Orchestration
Only after Phase 1 proves two real execution paths:
- add a small dispatcher for task classification and routing;
- add provider health/quota state and bounded retry/backoff;
- add Temporal only if workflows need durable multi-step execution beyond GitHub's built-in session lifecycle;
- evaluate OpenHands Agent Canvas/Cloud for a unified cockpit if it removes real friction.

### Phase 4 — Scale safely
Expand the catalogue to additional coding agents, UI builders, test/security tools, research systems and specialist APIs. Integrate each only when it provides a distinct, verified capability and has a permitted access method.

## First acceptance criteria

The first milestone is complete only when:
1. Two independent cloud execution paths have actually modified this repository.
2. Both changes are isolated in separate branches and returned as PRs.
3. CI has run and its results are recorded.
4. A second independent review has been recorded for each PR.
5. Provider usage/credit implications and access requirements are documented.
6. No changes were merged to main without human approval.

## Known limitations

- GitHub partner-agent support is currently documented as public preview; availability and model lists can change.
- Copilot partner agents consume GitHub Actions compute and AI credits.
- Codex Cloud requires a prepared/published environment for repeatable project-specific work.
- OpenHands Cloud/ACP has backend-specific agent and credential constraints.
- There is no evidence yet that two external agents have successfully completed tasks on this repository. This proposal is a plan, not a claim of completed integration.