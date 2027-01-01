"""Render the scheduled maintenance run as a concise GitHub Actions summary.

This script only reads local report files. It does not modify source files,
install packages, create commits, open pull requests, or deploy anything.
"""
from __future__ import annotations

import json
from pathlib import Path


def read_text(name: str) -> str:
    path = Path(name)
    return path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""


def read_exit(name: str) -> str:
    return read_text(name).strip() or "not run"


def dependency_summary() -> tuple[int, list[str]]:
    raw = read_text("dependency-audit.json")
    if not raw.strip():
        return 0, []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return 0, ["Dependency audit did not produce valid JSON; inspect the uploaded stderr."]

    # pip-audit's JSON manifest is an object containing a "dependencies" array.
    dependencies = data.get("dependencies", []) if isinstance(data, dict) else data
    vulnerable: list[str] = []
    vulnerability_count = 0
    for item in dependencies if isinstance(dependencies, list) else []:
        if not isinstance(item, dict):
            continue
        vulns = item.get("vulns") or []
        if vulns:
            vulnerability_count += len(vulns)
            name = item.get("name", "unknown")
            version = item.get("version", "unknown")
            ids = ", ".join(
                str(v.get("id", "unknown")) for v in vulns if isinstance(v, dict)
            )
            vulnerable.append(f"- {name} {version}: {ids or 'vulnerability reported'}")
    return vulnerability_count, vulnerable


def lint_summary() -> tuple[int, list[str]]:
    raw = read_text("ruff-results.json")
    if not raw.strip():
        return 0, []
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return 0, ["Ruff did not produce valid JSON; inspect the uploaded stderr."]
    if not isinstance(data, list):
        return 0, []
    lines = []
    for item in data[:20]:
        if isinstance(item, dict):
            location = item.get("filename", "unknown file")
            code = item.get("code") or "lint"
            message = item.get("message") or "issue"
            lines.append(f"- {location}: {code} — {message}")
    return len(data), lines


def main() -> None:
    test_exit = read_exit("pytest.exit")
    audit_exit = read_exit("audit.exit")
    ruff_exit = read_exit("ruff.exit")
    vuln_count, vulnerabilities = dependency_summary()
    lint_count, lint_items = lint_summary()

    print("# CreatorOS scheduled maintenance")
    print()
    print("| Check | Result |")
    print("|---|---|")
    print(f"| Pytest | {'PASS' if test_exit == '0' else 'FAIL / ' + test_exit} |")
    print(f"| pip-audit exit | {audit_exit} |")
    print(f"| Dependency vulnerabilities reported | {vuln_count} |")
    print(f"| Ruff exit | {ruff_exit} |")
    print(f"| Ruff findings | {lint_count} |")
    print()
    print("## Dependency findings")
    print("\\n".join(vulnerabilities) if vulnerabilities else "No vulnerabilities were parsed from the audit output.")
    print()
    print("## Static-analysis findings (first 20)")
    print("\\n".join(lint_items) if lint_items else "No Ruff findings were parsed.")
    print()
    print("## Interpretation")
    print("- A non-zero pip-audit exit can mean vulnerabilities or an audit/network failure; inspect the JSON and stderr artifact.")
    print("- Ruff findings are reported only; this job does not rewrite source files.")
    print("- This workflow does not run an autonomous coding agent, change dependencies, commit fixes, open PRs, or deploy.")
    print("- Scheduled GitHub Actions runs use the default branch and can be delayed by GitHub load.")


if __name__ == "__main__":
    main()
