"""Capability registry and safe task routing for external engineering tools.

This module describes execution paths; it does not authenticate or launch them.
A tool is eligible only after an operator explicitly enables it and verifies
that its credentials, quota, and isolated workspace are working.
"""
from dataclasses import dataclass
from enum import StrEnum


class EngineeringTaskType(StrEnum):
    RESEARCH = "research"
    IMPLEMENTATION = "implementation"
    TESTING = "testing"
    SECURITY_REVIEW = "security_review"
    CODE_REVIEW = "code_review"
    DOCUMENTATION = "documentation"


class ExecutionMode(StrEnum):
    GITHUB_AGENT = "github_agent"
    CLOUD_CODING_AGENT = "cloud_coding_agent"
    ACP_CLI = "acp_cli"
    MODEL_API = "model_api"


class TaskRisk(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EngineeringTaskState(StrEnum):
    QUEUED = "queued"
    ASSIGNED = "assigned"
    RUNNING = "running"
    BLOCKED = "blocked"
    REVIEW = "review"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    OUTCOME_UNKNOWN = "outcome_unknown"


_RISK_RANK = {
    TaskRisk.LOW: 0,
    TaskRisk.MEDIUM: 1,
    TaskRisk.HIGH: 2,
    TaskRisk.CRITICAL: 3,
}


@dataclass(frozen=True, slots=True)
class ToolCapability:
    tool_id: str
    vendor: str
    execution_mode: ExecutionMode
    task_types: frozenset[EngineeringTaskType]
    enabled: bool = False
    verified: bool = False
    isolated_workspace: bool = True
    max_risk: TaskRisk = TaskRisk.MEDIUM
    priority: int = 100
    max_task_cost_usd: float | None = None
    access_notes: str = ""


@dataclass(frozen=True, slots=True)
class EngineeringTask:
    task_id: str
    title: str
    task_type: EngineeringTaskType
    objective: str
    acceptance_criteria: tuple[str, ...]
    allowed_paths: tuple[str, ...]
    prohibited_actions: tuple[str, ...]
    risk: TaskRisk = TaskRisk.MEDIUM
    estimated_cost_usd: float | None = None
    state: EngineeringTaskState = EngineeringTaskState.QUEUED


@dataclass(frozen=True, slots=True)
class RoutingDecision:
    selected_tool_id: str | None
    eligible_tool_ids: tuple[str, ...]
    reason: str


# Catalogue entries are intentionally disabled until real account access,
# authentication, quota, and isolated execution have been verified.
TOOL_CATALOG: tuple[ToolCapability, ...] = (
    ToolCapability(
        "github_copilot_cloud", "GitHub", ExecutionMode.GITHUB_AGENT,
        frozenset(EngineeringTaskType), priority=10,
        access_notes="Requires eligible Copilot plan and repository agent settings.",
    ),
    ToolCapability(
        "codex_cloud", "OpenAI", ExecutionMode.CLOUD_CODING_AGENT,
        frozenset(EngineeringTaskType), priority=20,
        access_notes="Requires an eligible account and a prepared cloud environment.",
    ),
    ToolCapability(
        "openhands_acp", "OpenHands", ExecutionMode.ACP_CLI,
        frozenset(EngineeringTaskType), priority=30,
        access_notes="Backend must host the selected CLI and its authorized credentials.",
    ),
    ToolCapability(
        "litellm_model_api", "LiteLLM", ExecutionMode.MODEL_API,
        frozenset({
            EngineeringTaskType.RESEARCH,
            EngineeringTaskType.DOCUMENTATION,
            EngineeringTaskType.SECURITY_REVIEW,
            EngineeringTaskType.CODE_REVIEW,
        }),
        priority=50,
        access_notes="Routes configured model APIs; it is not a coding-agent subscription router.",
    ),
)


def validate_task(task: EngineeringTask) -> tuple[str, ...]:
    """Validate a bounded task contract before dispatch."""
    errors: list[str] = []
    if not task.task_id.strip():
        errors.append("task_id is required")
    if not task.title.strip():
        errors.append("title is required")
    if not task.objective.strip():
        errors.append("objective is required")
    if not task.acceptance_criteria or any(not item.strip() for item in task.acceptance_criteria):
        errors.append("non-empty acceptance criteria are required")
    if not task.allowed_paths or any(not item.strip() for item in task.allowed_paths):
        errors.append("at least one allowed repository path is required")
    if task.estimated_cost_usd is not None and task.estimated_cost_usd < 0:
        errors.append("estimated_cost_usd cannot be negative")
    if not task.prohibited_actions or any(not item.strip() for item in task.prohibited_actions):
        errors.append("explicit prohibited actions are required")
    return tuple(errors)


def select_tool(
    task: EngineeringTask,
    tools: tuple[ToolCapability, ...] = TOOL_CATALOG,
) -> RoutingDecision:
    """Choose only a verified, enabled tool that satisfies task and risk limits.

    No tool is selected by default. An ambiguous execution outcome must be
    reconciled by the caller before any retry or fallback is attempted.
    """
    task_errors = validate_task(task)
    if task_errors:
        return RoutingDecision(None, (), "invalid task contract: " + "; ".join(task_errors))

    eligible = [
        tool for tool in tools
        if tool.enabled
        and tool.verified
        and task.task_type in tool.task_types
        and (task.risk != TaskRisk.CRITICAL or tool.max_risk == TaskRisk.CRITICAL)
        and _RISK_RANK[task.risk] <= _RISK_RANK[tool.max_risk]
        and tool.isolated_workspace
        and (
            tool.max_task_cost_usd is None
            or (
                task.estimated_cost_usd is not None
                and task.estimated_cost_usd <= tool.max_task_cost_usd
            )
        )
    ]
    eligible.sort(key=lambda tool: (tool.priority, tool.tool_id))
    ids = tuple(tool.tool_id for tool in eligible)
    if not eligible:
        return RoutingDecision(
            None, (), "no enabled, verified tool satisfies task type, risk, isolation, and budget constraints"
        )
    return RoutingDecision(ids[0], ids, "selected highest-priority eligible execution path")


def may_retry_or_fallback(state: EngineeringTaskState) -> bool:
    """Unknown submission outcomes must be reconciled, never blindly retried."""
    return state not in {
        EngineeringTaskState.RUNNING,
        EngineeringTaskState.REVIEW,
        EngineeringTaskState.OUTCOME_UNKNOWN,
        EngineeringTaskState.ACCEPTED,
        EngineeringTaskState.REJECTED,
    }
