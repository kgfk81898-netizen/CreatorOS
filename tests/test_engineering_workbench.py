import pytest

from creatoros.engineering_workbench import (
    EngineeringTask,
    EngineeringTaskState,
    EngineeringTaskType,
    ExecutionMode,
    TaskRisk,
    ToolCapability,
    may_retry_or_fallback,
    select_tool,
    validate_task,
)


def task(**overrides):
    values = dict(
        task_id="eng-001",
        title="Add an isolated provider adapter",
        task_type=EngineeringTaskType.IMPLEMENTATION,
        objective="Add a bounded adapter without changing existing provider contracts.",
        acceptance_criteria=("Unit tests cover success and failure.", "CI passes."),
        allowed_paths=("creatoros/providers/", "tests/"),
        prohibited_actions=("Do not merge to main.", "Do not access production secrets."),
        risk=TaskRisk.MEDIUM,
        estimated_cost_usd=2.0,
    )
    values.update(overrides)
    return EngineeringTask(**values)


def tool(**overrides):
    values = dict(
        tool_id="test-agent",
        vendor="Example",
        execution_mode=ExecutionMode.CLOUD_CODING_AGENT,
        task_types=frozenset({EngineeringTaskType.IMPLEMENTATION}),
        enabled=True,
        verified=True,
        isolated_workspace=True,
        max_risk=TaskRisk.HIGH,
        priority=10,
        max_task_cost_usd=5.0,
    )
    values.update(overrides)
    return ToolCapability(**values)


def test_task_contract_requires_scope_and_acceptance_criteria():
    invalid = task(allowed_paths=(), acceptance_criteria=())
    errors = validate_task(invalid)
    assert "non-empty acceptance criteria are required" in errors
    assert "at least one allowed repository path is required" in errors
    assert "explicit prohibited actions are required" in validate_task(task(prohibited_actions=()))


def test_router_never_selects_disabled_or_unverified_tools():
    decision = select_tool(task(), (tool(enabled=False), tool(verified=False)))
    assert decision.selected_tool_id is None
    assert decision.eligible_tool_ids == ()


def test_router_selects_highest_priority_eligible_tool():
    slow = tool(tool_id="slow", priority=20)
    fast = tool(tool_id="fast", priority=5)
    decision = select_tool(task(), (slow, fast))
    assert decision.selected_tool_id == "fast"
    assert decision.eligible_tool_ids == ("fast", "slow")


def test_router_enforces_task_type_risk_isolation_and_budget():
    candidates = (
        tool(tool_id="wrong-type", task_types=frozenset({EngineeringTaskType.RESEARCH})),
        tool(tool_id="unsafe", isolated_workspace=False),
        tool(tool_id="over-budget", max_task_cost_usd=1.0),
        tool(tool_id="too-risky", max_risk=TaskRisk.LOW),
        tool(tool_id="unknown-budget", max_task_cost_usd=5.0),
    )
    decision = select_tool(task(), candidates)
    assert decision.selected_tool_id is None
    assert select_tool(task(risk=TaskRisk.LOW), (tool(isolated_workspace=False),)).selected_tool_id is None
    assert select_tool(task(estimated_cost_usd=None), (tool(),)).selected_tool_id is None


def test_critical_tasks_require_explicit_critical_capability():
    decision = select_tool(task(risk=TaskRisk.CRITICAL), (tool(max_risk=TaskRisk.HIGH),))
    assert decision.selected_tool_id is None
    approved = tool(max_risk=TaskRisk.CRITICAL)
    assert select_tool(task(risk=TaskRisk.CRITICAL), (approved,)).selected_tool_id == "test-agent"


@pytest.mark.parametrize(
    "state,expected",
    [
        (EngineeringTaskState.QUEUED, True),
        (EngineeringTaskState.ASSIGNED, True),
        (EngineeringTaskState.BLOCKED, True),
        (EngineeringTaskState.RUNNING, False),
        (EngineeringTaskState.REVIEW, False),
        (EngineeringTaskState.OUTCOME_UNKNOWN, False),
        (EngineeringTaskState.ACCEPTED, False),
        (EngineeringTaskState.REJECTED, False),
    ],
)
def test_retry_policy_blocks_ambiguous_and_terminal_states(state, expected):
    assert may_retry_or_fallback(state) is expected
