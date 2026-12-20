"""DORA metric calculations.

Pure functions over Deployment, PullRequest and Incident records, with no I/O,
so the definitions can be tested against fixed data. Definitions:

- Deployment frequency: successful deployments per week.
- Lead time for changes: from a merged PR's first commit to the first
  successful deployment that finished at or after the merge.
- Change failure rate: failed deployments / finished deployments.
- Recovery time: from a failed deployment to the next successful one. A run
  of consecutive failures counts once, from the first failure.

Incidents (issues with a chosen label) are optional. Each one is blamed on the
last successful deployment that finished before the issue was opened. That
deployment then counts as failed in the change failure rate (once, however many
incidents it caused), and each closed incident adds a recovery time, from opened
to closed. It still counts towards deployment frequency: it did deploy.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import median

from .models import Deployment, Incident, PullRequest


@dataclass(frozen=True)
class LeadTime:
    pr: PullRequest
    deployment: Deployment
    duration: timedelta


@dataclass(frozen=True)
class Recovery:
    failed: Deployment
    recovered_by: Deployment
    duration: timedelta


@dataclass(frozen=True)
class CausedIncident:
    incident: Incident
    deployment: Deployment

    @property
    def duration(self) -> timedelta | None:
        if self.incident.closed_at is None:
            return None
        return self.incident.closed_at - self.incident.opened_at


@dataclass(frozen=True)
class Summary:
    deployments: int  # successful, including any that went on to cause an incident
    failed: int  # ended in failure or error, or caused an incident
    change_failure_rate: float | None
    median_lead_time: timedelta | None
    median_recovery_time: timedelta | None
    failed_from_incidents: int = 0  # the part of `failed` that did deploy successfully

    @property
    def finished(self) -> int:
        return self.deployments + self.failed - self.failed_from_incidents


def _by_finish(deployments: list[Deployment]) -> list[Deployment]:
    return sorted(deployments, key=lambda d: d.finished_at)


def lead_times(prs: list[PullRequest], deployments: list[Deployment]) -> list[LeadTime]:
    """Pair each merged PR with the first successful deployment after its merge.

    PRs merged after the last successful deployment haven't shipped yet and
    are left out.
    """
    successes = [d for d in _by_finish(deployments) if d.succeeded]
    result = []
    for pr in prs:
        shipped_by = next((d for d in successes if d.finished_at >= pr.merged_at), None)
        if shipped_by is not None:
            result.append(LeadTime(pr, shipped_by, shipped_by.finished_at - pr.first_commit_at))
    return result


def recoveries(deployments: list[Deployment]) -> list[Recovery]:
    """Time from each failure (or run of failures) to the next success."""
    result = []
    first_failure: Deployment | None = None
    for d in _by_finish(deployments):
        if not d.succeeded:
            first_failure = first_failure or d
        elif first_failure is not None:
            result.append(Recovery(first_failure, d, d.finished_at - first_failure.finished_at))
            first_failure = None
    return result


def caused_incidents(
    deployments: list[Deployment], incidents: Sequence[Incident]
) -> list[CausedIncident]:
    """Pair each incident with the successful deployment that was live when it was opened.

    Incidents opened before the first successful deployment have nothing to
    blame in this period and are left out.
    """
    successes = [d for d in _by_finish(deployments) if d.succeeded]
    result = []
    for incident in sorted(incidents, key=lambda i: i.opened_at):
        live = [d for d in successes if d.finished_at <= incident.opened_at]
        if live:
            result.append(CausedIncident(incident, live[-1]))
    return result


def change_failure_rate(
    deployments: list[Deployment], caused: Sequence[CausedIncident] = ()
) -> float | None:
    if not deployments:
        return None
    blamed = {c.deployment.id for c in caused}
    return sum(not d.succeeded or d.id in blamed for d in deployments) / len(deployments)


def _median(durations: list[timedelta]) -> timedelta | None:
    return median(durations) if durations else None


def _summary(
    deployments: list[Deployment],
    caused: Sequence[CausedIncident],
    lead: list[timedelta],
    recovery: list[timedelta],
) -> Summary:
    blamed = {c.deployment.id for c in caused}
    from_incidents = sum(d.id in blamed for d in deployments)
    return Summary(
        deployments=sum(d.succeeded for d in deployments),
        failed=sum(not d.succeeded for d in deployments) + from_incidents,
        change_failure_rate=change_failure_rate(deployments, caused),
        median_lead_time=_median(lead),
        median_recovery_time=_median(recovery),
        failed_from_incidents=from_incidents,
    )


def summarise(
    prs: list[PullRequest], deployments: list[Deployment], incidents: Sequence[Incident] = ()
) -> Summary:
    caused = caused_incidents(deployments, incidents)
    return _summary(
        deployments,
        caused,
        [lt.duration for lt in lead_times(prs, deployments)],
        [r.duration for r in recoveries(deployments)]
        + [c.duration for c in caused if c.duration is not None],
    )


def week_start(moment: datetime) -> date:
    """Monday of the ISO week containing `moment`."""
    day = moment.date()
    return day - timedelta(days=day.weekday())


def weekly(
    prs: list[PullRequest], deployments: list[Deployment], incidents: Sequence[Incident] = ()
) -> dict[date, Summary]:
    """One Summary per week that had any deployment activity or closed an incident.

    Each metric is attributed to the week its outcome landed: a deployment by
    when it finished, a lead time by its deployment, a recovery by the
    deployment that fixed it or by when its incident was closed. All of them are
    worked out across the whole period first, so a change merged one week and
    shipped the next is still counted.
    """
    all_lead_times = lead_times(prs, deployments)
    caused = caused_incidents(deployments, incidents)
    all_recoveries = [(r.recovered_by.finished_at, r.duration) for r in recoveries(deployments)]
    all_recoveries += [(c.incident.closed_at, c.duration) for c in caused if c.duration is not None]

    weeks = {week_start(d.finished_at) for d in deployments}
    weeks |= {week_start(recovered_at) for recovered_at, _ in all_recoveries}
    return {
        week: _summary(
            [d for d in deployments if week_start(d.finished_at) == week],
            caused,
            [lt.duration for lt in all_lead_times if week_start(lt.deployment.finished_at) == week],
            [duration for at, duration in all_recoveries if week_start(at) == week],
        )
        for week in sorted(weeks)
    }
