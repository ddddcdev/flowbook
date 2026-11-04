"""
Validation issues and run exit codes.

Steps report issues by returning ``_issues``: a list of dicts with at least ``severity`` and
``message``. Severities: ``error`` (validation failed), ``warning``, ``review`` (needs a human
check). Issues are not persisted as artifacts; the executor collects them into
``RunInfo.issues`` and into the run result meta.

Exit codes (CLI ``flowbook run``; also exposed to API clients as ``exit_code``):
- 0: succeeded, no warnings / issues
- 1: succeeded with warnings or warning / review issues
- 2: validation error (an ``error`` issue) or the run failed
- 3: invalid input (bad arguments, unreadable plan, missing inputs, preflight failure)
"""

from __future__ import annotations

from typing import Any

SEVERITIES = ("error", "warning", "review")

EXIT_OK = 0
EXIT_WARNINGS = 1
EXIT_VALIDATION_ERROR = 2
EXIT_INPUT_ERROR = 3


def issue(severity: str, message: str, **fields: Any) -> dict[str, Any]:
    """Build an issue dict for a step's ``_issues`` output."""
    if severity not in SEVERITIES:
        raise ValueError(f"unknown severity: {severity} (allowed: {', '.join(SEVERITIES)})")
    return {"severity": severity, "message": message, **fields}


def normalize_issue(rec: dict[str, Any], step: str) -> dict[str, Any]:
    sev = str(rec.get("severity", "error"))
    if sev not in SEVERITIES:
        sev = "error"
    out = {**rec, "severity": sev, "message": str(rec.get("message", ""))}
    out.setdefault("step", step)
    return out


def count_issues(issues: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = dict.fromkeys(SEVERITIES, 0)
    for i in issues:
        sev = i.get("severity")
        if sev in counts:
            counts[sev] += 1
    return counts


def exit_code(status: str, warnings: list[str], issues: list[dict[str, Any]]) -> int:
    counts = count_issues(issues)
    if status != "succeeded" or counts["error"]:
        return EXIT_VALIDATION_ERROR
    if warnings or counts["warning"] or counts["review"]:
        return EXIT_WARNINGS
    return EXIT_OK
