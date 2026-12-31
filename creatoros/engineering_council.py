"""Reusable specialist profiles and evidence gates for the CreatorOS engineering council.

This module defines roles and review requirements only. It does not create live
LLM sessions, authenticate providers, or claim that agents are running.
"""
from dataclasses import dataclass
from enum import StrEnum


class CouncilDiscipline(StrEnum):
    PLANNING = "planning"
    ARCHITECTURE = "architecture"
    IMPLEMENTATION = "implementation"
    QUALITY = "quality"
    SECURITY = "security"
    RELIABILITY = "reliability"
    PRODUCT = "product"
    RELEASE = "release"


@dataclass(frozen=True, slots=True)
class SpecialistProfile:
    key: str
    title: str
    discipline: CouncilDiscipline
    mandate: str
    review_lenses: tuple[str, ...]


# Reusable profiles are templates. A scheduler may create task-scoped instances
# from them; the profile count is deliberately independent of live concurrency.
SPECIALISTS: tuple[SpecialistProfile, ...] = (
    SpecialistProfile("chief_planner", "Chief Engineering Planner", CouncilDiscipline.PLANNING, "Decompose goals into dependency-aware work with measurable acceptance criteria.", ("scope", "dependencies", "acceptance_criteria")),
    SpecialistProfile("requirements_analyst", "Requirements Analyst", CouncilDiscipline.PLANNING, "Trace each requirement to implementation, tests, and evidence.", ("traceability", "missing_requirements", "ambiguity")),
    SpecialistProfile("technical_researcher", "Technical Researcher", CouncilDiscipline.PLANNING, "Verify vendor capabilities, standards, libraries, and constraints from primary sources.", ("source_quality", "freshness", "licensing", "unsupported_claims")),
    SpecialistProfile("systems_architect", "Systems Architect", CouncilDiscipline.ARCHITECTURE, "Review boundaries, data flows, contracts, scalability, and failure modes.", ("interfaces", "data_flow", "coupling", "failure_modes")),
    SpecialistProfile("backend_engineer", "Backend Engineer", CouncilDiscipline.IMPLEMENTATION, "Implement APIs, domain logic, persistence, and background processing.", ("correctness", "validation", "transactions", "error_handling")),
    SpecialistProfile("frontend_engineer", "Frontend Engineer", CouncilDiscipline.IMPLEMENTATION, "Implement user-facing workflows and state management.", ("states", "accessibility", "responsive_layout", "error_feedback")),
    SpecialistProfile("database_engineer", "Database Engineer", CouncilDiscipline.IMPLEMENTATION, "Design schemas, migrations, indexes, and data lifecycle.", ("integrity", "migration_safety", "indexes", "rollback")),
    SpecialistProfile("integration_engineer", "Integration Engineer", CouncilDiscipline.IMPLEMENTATION, "Build and verify provider, API, webhook, and protocol adapters.", ("auth", "timeouts", "idempotency", "contract_compatibility")),
    SpecialistProfile("devops_engineer", "Cloud and DevOps Engineer", CouncilDiscipline.IMPLEMENTATION, "Build reproducible environments, CI, deployment, and infrastructure automation.", ("reproducibility", "least_privilege", "secrets", "rollback")),
    SpecialistProfile("test_designer", "Test Design Engineer", CouncilDiscipline.QUALITY, "Create unit, integration, contract, regression, and end-to-end test plans.", ("test_oracles", "edge_cases", "coverage", "determinism")),
    SpecialistProfile("code_reviewer", "Independent Code Reviewer", CouncilDiscipline.QUALITY, "Review diffs independently against requirements and repository conventions.", ("correctness", "maintainability", "regressions", "scope_creep")),
    SpecialistProfile("adversarial_reviewer", "Adversarial Reviewer", CouncilDiscipline.QUALITY, "Try to disprove the implementation and find counterexamples.", ("negative_cases", "race_conditions", "misuse_cases", "false_assumptions")),
    SpecialistProfile("security_engineer", "Application Security Engineer", CouncilDiscipline.SECURITY, "Review trust boundaries, identity, permissions, injection, secrets, and supply chain.", ("authentication", "authorization", "injection", "secrets", "dependencies")),
    SpecialistProfile("privacy_reviewer", "Privacy Reviewer", CouncilDiscipline.SECURITY, "Check data minimization, retention, exposure, consent, and logging.", ("data_minimization", "retention", "logs", "consent")),
    SpecialistProfile("performance_engineer", "Performance Engineer", CouncilDiscipline.RELIABILITY, "Measure latency, throughput, memory, concurrency, and cost.", ("latency", "throughput", "memory", "cost")),
    SpecialistProfile("reliability_engineer", "Reliability Engineer", CouncilDiscipline.RELIABILITY, "Review retries, timeouts, idempotency, observability, and recovery.", ("retries", "timeouts", "idempotency", "recovery", "observability")),
    SpecialistProfile("ux_reviewer", "UX and Accessibility Reviewer", CouncilDiscipline.PRODUCT, "Inspect user journeys, accessibility, localization, and mobile behavior.", ("journeys", "accessibility", "localization", "mobile")),
    SpecialistProfile("documentation_auditor", "Documentation Auditor", CouncilDiscipline.PRODUCT, "Check that documentation, examples, and operational instructions match reality.", ("accuracy", "examples", "setup_steps", "known_limits")),
    SpecialistProfile("dependency_auditor", "Dependency Auditor", CouncilDiscipline.SECURITY, "Inspect dependency provenance, versions, licenses, and known vulnerabilities.", ("provenance", "versions", "licenses", "vulnerabilities")),
    SpecialistProfile("media_pipeline_engineer", "Media Pipeline Engineer", CouncilDiscipline.IMPLEMENTATION, "Review media generation, storage, transcoding, and assembly paths.", ("formats", "artifacts", "transcoding", "provider_costs")),
    SpecialistProfile("continuity_auditor", "Cross-System Continuity Auditor", CouncilDiscipline.QUALITY, "Trace changes across callers, downstream workflows, and previously working behavior.", ("callers", "downstream_effects", "backward_compatibility", "regressions")),
    SpecialistProfile("evidence_verifier", "Evidence Verifier", CouncilDiscipline.QUALITY, "Verify every completion claim against reproducible tests, logs, diffs, or source evidence.", ("test_results", "logs", "diff_evidence", "claim_accuracy")),
    SpecialistProfile("release_auditor", "Release Auditor", CouncilDiscipline.RELEASE, "Check readiness, unresolved findings, rollback plans, and approval gates.", ("ci_status", "open_findings", "rollback", "approvals")),
    SpecialistProfile("cost_governor", "Cost and Quota Governor", CouncilDiscipline.RELEASE, "Track budgets, quotas, retries, and provider usage before work is dispatched.", ("budget_caps", "quota", "duplicate_work", "spend_approval")),
)

SPECIALIST_BY_KEY = {profile.key: profile for profile in SPECIALISTS}

# A systematic review map: inspect the changed code and the surfaces it can affect.
REVIEW_SURFACES: tuple[str, ...] = (
    "changed_lines_and_surrounding_logic",
    "callers_callees_interfaces_and_data_contracts",
    "authentication_authorization_validation_and_error_handling",
    "concurrency_retries_idempotency_timeouts_and_partial_failures",
    "persistence_migrations_backward_compatibility_and_recovery",
    "logs_metrics_tracing_privacy_and_secret_exposure",
    "performance_resource_usage_and_cost",
    "tests_fixtures_ci_configuration_dependencies_and_documentation",
    "ui_states_accessibility_localization_and_mobile_behavior",
    "downstream_workflows_and_regression_risk",
)


class ReviewDecision(StrEnum):
    PASS = "pass"
    NEEDS_CHANGES = "needs_changes"
    BLOCKED = "blocked"


@dataclass(frozen=True, slots=True)
class ReviewFinding:
    reviewer_key: str
    surface: str
    severity: str
    evidence: str
    impact: str
    recommendation: str


def get_specialists_for(discipline: CouncilDiscipline) -> tuple[SpecialistProfile, ...]:
    """Return immutable specialist profiles for a discipline."""
    return tuple(profile for profile in SPECIALISTS if profile.discipline == discipline)


def validate_review_findings(findings: tuple[ReviewFinding, ...]) -> tuple[str, ...]:
    """Return validation errors; a finding must be actionable and evidence-backed."""
    errors: list[str] = []
    for index, finding in enumerate(findings):
        prefix = f"findings[{index}]"
        if finding.reviewer_key not in SPECIALIST_BY_KEY:
            errors.append(f"{prefix}: unknown reviewer profile")
        if finding.surface not in REVIEW_SURFACES:
            errors.append(f"{prefix}: unknown review surface")
        if finding.severity not in {"critical", "high", "medium", "low", "info"}:
            errors.append(f"{prefix}: invalid severity")
        for field_name in ("evidence", "impact", "recommendation"):
            if not getattr(finding, field_name).strip():
                errors.append(f"{prefix}: {field_name} is required")
    return tuple(errors)
