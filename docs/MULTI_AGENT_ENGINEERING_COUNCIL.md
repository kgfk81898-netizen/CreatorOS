# Multi-Agent Engineering Council for CreatorOS

Status: proposed operating model; integrations are not live until an end-to-end run proves them.

## 1. User intent

CreatorOS is to be built and continuously examined by a large, coordinated population of capable AI agents. The target scale is up to 1,000 agent instances/roles over time, not 1,000 unrelated products or a claim that 1,000 paid model subscriptions are available.

Agents should behave as accountable specialists: they inspect evidence, challenge assumptions, examine neighboring code and downstream effects, test changes, and explain why a result is safe to accept. They are not decorative personas and must not merely agree with one another.

## 2. What an "agent" means

An agent is a bounded worker with:
- a defined responsibility and expertise profile;
- a model/harness and tool permissions selected for the task;
- scoped repository, issue, and workspace access;
- explicit inputs, outputs, acceptance criteria, and evidence requirements;
- a persistent task record and provenance;
- a reviewer or escalation path independent of its own conclusions.

The system may create many task-specific instances from a smaller set of reusable specialist profiles. The target of 1,000 is a capacity/design goal, not a requirement to keep 1,000 sessions running simultaneously.

## 3. Council structure

### A. Direction and planning
- Chief engineering planner: turns goals into dependency-aware work packages.
- Product/requirements analysts: trace every requirement to implementation and tests.
- Systems architects: review boundaries, data flows, contracts, migrations, and failure modes.
- Technical research agents: investigate tools, standards, libraries, and vendor constraints using primary sources.

### B. Implementation specialists
- Backend, frontend, mobile, database, API, infrastructure, DevEx, media pipeline, and integration engineers.
- Each implementation task is isolated to a branch/worktree or disposable cloud workspace.
- No agent writes directly to the protected main branch.

### C. Independent scrutiny
- Code reviewers examine correctness, maintainability, and unintended side effects.
- Test engineers design unit, integration, contract, regression, and end-to-end tests.
- Security reviewers inspect authentication, authorization, secrets, dependencies, injection risks, and supply-chain exposure.
- Performance/reliability reviewers inspect load, latency, memory, retries, idempotency, observability, and recovery.
- UX/accessibility reviewers inspect workflows, usability, accessibility, and responsive behavior.
- Adversarial reviewers actively search for counterexamples and failure cases rather than confirming the implementer's narrative.

### D. Evidence and release control
- A verification lead checks that every claim is backed by test output, logs, diffs, or reproducible steps.
- A release auditor checks acceptance criteria, unresolved review threads, CI status, migration/rollback plans, and risk.
- Human owner approval remains required for merge, deployment, destructive changes, secret access, and spend above approved caps.

## 4. Review every relevant surface

For each change, reviewers should inspect:
1. the changed lines and their surrounding implementation;
2. callers, callees, interfaces, schemas, and data contracts;
3. authentication, authorization, validation, and error handling;
4. concurrency, retries, idempotency, timeouts, and partial failures;
5. persistence, migrations, backward compatibility, and recovery;
6. logs, metrics, tracing, privacy, and secret exposure;
7. performance and resource/cost implications;
8. tests, fixtures, CI configuration, dependency changes, and documentation;
9. UI states, accessibility, localization, and mobile behavior when applicable;
10. downstream workflows and previously working behavior that may regress.

"Every inch" means systematic, risk-weighted coverage with traceable checklists and automated evidence; it does not mean pretending that a model can prove every possible behavior.

## 5. Deliberation and disagreement

- The implementer does not serve as the sole reviewer.
- At least one reviewer should use a different model/provider or a deterministic tool where possible.
- High-risk changes receive multiple independent reviews, including an adversarial pass.
- Reviewers return findings with severity, exact file/line or reproduction, impact, and suggested correction.
- A coordinator deduplicates findings but cannot silently discard a valid objection.
- Disagreements are resolved by tests, source evidence, documented trade-offs, or human decision—not by majority vote or confident wording.
- Re-review is required after material fixes.

## 6. Scaling to 1,000

Do not launch 1,000 concurrent agents by default. Use hierarchical, bounded concurrency:
- a small number of planning/coordinator agents;
- workstream leads that split tasks;
- specialist workers created only when there is a concrete task;
- independent review pools;
- a verification/release gate.

Scale by queue depth, task independence, provider quotas, budget, and workspace capacity. Apply per-provider concurrency and spend caps, backpressure, cancellation, and fair scheduling. Prefer parallel work only for independent tasks; serialize conflicting edits and shared migrations.

Measure quality by escaped defects, review precision, test coverage of requirements, regression rate, rework, lead time, cost per accepted change, and security findings—not raw agent count.

## 7. Tool and model diversity

Use the capability registry and adapters described in `AI_ENGINEERING_WORKBENCH.md`. Potential execution harnesses include OpenHands/ACP, Codex Cloud, GitHub Copilot coding agent, Claude Code, and Gemini CLI, subject to actual account access and supported authentication.

Keep model API routing separate from coding-agent subscription sessions. LiteLLM is for configured model APIs; it does not pool consumer subscriptions or control arbitrary coding-agent CLIs. Provider selection must account for capability, independent model lineage, access, quota, cost, latency, and reliability.

## 8. Required task record

Every task record must include:
- task ID, parent goal, owner, priority, risk, dependencies;
- exact scope and prohibited changes;
- acceptance criteria and verification plan;
- assigned agent profile, provider/harness, model identifier where available;
- workspace/branch and external run identifiers;
- tool calls or material actions, timestamps, and usage/cost where available;
- changed files, test commands, raw results, and artifact links;
- reviewer identities/profiles, findings, dispositions, and unresolved concerns;
- final decision and human approval record.

## 9. Safety and trust boundaries

Agents are untrusted contributors, not authorities. Use least-privilege tokens, isolated workspaces, secret stores, reviewed dependencies, and safe GitHub Actions triggers. Never execute untrusted PR code in a privileged `pull_request_target` context. Do not copy OAuth credentials into cloud sandboxes unless the provider explicitly supports that method and the account owner authorizes it. Never evade quotas through account rotation. Do not retry ambiguous paid or mutating requests until the original state is reconciled.

## 10. Initial rollout

1. Keep the current architecture PR documentation-only until reviewed.
2. Verify two genuinely accessible cloud execution paths against this repository.
3. Create separate small tasks for each path and capture their logs/diffs.
4. Run independent review and deterministic CI.
5. Implement the typed agent/tool registry and persistent task ledger.
6. Add the dispatcher and bounded concurrency.
7. Add specialist review profiles and risk-based review policies.
8. Introduce durable orchestration only after a real backend and workers are deployed.
9. Expand the number of profiles and instances based on measured quality and operating limits.

## 11. Current reality

This is a design specification, not evidence that 1,000 agents are running. At present, this ChatGPT session can help plan, inspect repository content through connected GitHub actions, research, and prepare changes. It cannot truthfully claim to be 1,000 continuously running agents, keep executing after the session ends, or authenticate external accounts without their supported authorization. External coding agents and cloud execution must be enabled and tested separately.
