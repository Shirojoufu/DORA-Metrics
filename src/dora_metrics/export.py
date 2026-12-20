"""Machine-readable output: the JSON report and the shields.io badge."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from .metrics import Summary

# Raise this if a field is renamed, removed or changes meaning. Adding one is fine.
SCHEMA_VERSION = 1


def _hours(d: timedelta | None) -> float | None:
    return None if d is None else round(d.total_seconds() / 3600, 2)


def _metrics(s: Summary) -> dict:
    rate = s.change_failure_rate
    return {
        "deployments": s.deployments,
        "failed": s.failed,
        "failed_from_incidents": s.failed_from_incidents,
        "change_failure_rate": None if rate is None else round(rate, 4),
        "median_lead_time_hours": _hours(s.median_lead_time),
        "median_recovery_time_hours": _hours(s.median_recovery_time),
    }


def report(
    repo: str, environment: str, days: int, overall: Summary, weeks: dict[date, Summary]
) -> dict:
    """The whole report as JSON-ready data. A metric with nothing to measure is null."""
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "repo": repo,
        "environment": environment,
        "days": days,
        "deployments_per_week": round(overall.deployments / (days / 7), 2),
        **_metrics(overall),
        "weeks": [{"week": week.isoformat(), **_metrics(s)} for week, s in weeks.items()],
    }


def badge(days: int, overall: Summary) -> dict:
    """A shields.io endpoint badge: https://shields.io/badges/endpoint-badge"""
    return {
        "schemaVersion": 1,
        "label": "deploys/week",
        "message": f"{overall.deployments / (days / 7):.1f}",
        "color": "blue",
    }
