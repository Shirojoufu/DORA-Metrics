"""Command-line entry point: `dora owner/name`."""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx

from . import export
from .github import GitHub, RepoNotFound, find_token
from .metrics import Summary, summarise, weekly


def _duration(d: timedelta | None) -> str:
    if d is None:
        return "-"
    hours = d.total_seconds() / 3600
    if hours < 1:
        return f"{round(hours * 60)}m"
    if hours < 48:
        return f"{hours:.1f}h"
    return f"{hours / 24:.1f}d"


def _rate(r: float | None) -> str:
    return "-" if r is None else f"{r:.0%}"


def _failures(s: Summary) -> str:
    text = f"{s.failed} of {s.finished}"
    if s.failed_from_incidents:
        text += f", {s.failed_from_incidents} from incidents"
    return text


def _print_report(repo: str, env: str, days: int, overall: Summary, weeks) -> None:
    per_week = overall.deployments / (days / 7)
    print(f"DORA metrics for {repo} ({env}), last {days} days\n")
    noun = "deploy" if overall.deployments == 1 else "deploys"
    print(f"  Deployment frequency   {overall.deployments} {noun} ({per_week:.1f}/week)")
    print(f"  Lead time for changes  {_duration(overall.median_lead_time)} (median)")
    print(f"  Change failure rate    {_rate(overall.change_failure_rate)} ({_failures(overall)})")
    print(f"  Recovery time          {_duration(overall.median_recovery_time)} (median)")
    if weeks:
        print(
            f"\n  {'Week of':<12}{'Deploys':>8}{'Failed':>8}{'CFR':>6}{'Lead':>8}{'Recovery':>10}"
        )
        for week, s in weeks.items():
            print(
                f"  {week.isoformat():<12}{s.deployments:>8}{s.failed:>8}"
                f"{_rate(s.change_failure_rate):>6}{_duration(s.median_lead_time):>8}"
                f"{_duration(s.median_recovery_time):>10}"
            )


def _print_markdown(repo: str, env: str, days: int, overall: Summary, weeks) -> None:
    """The same report as GitHub-flavored Markdown, e.g. for a job summary."""
    per_week = overall.deployments / (days / 7)
    noun = "deploy" if overall.deployments == 1 else "deploys"
    print(f"### DORA metrics for {repo} ({env}), last {days} days\n")
    print("| Metric | Value |\n|---|---|")
    print(f"| Deployment frequency | {overall.deployments} {noun} ({per_week:.1f}/week) |")
    print(f"| Lead time for changes | {_duration(overall.median_lead_time)} (median) |")
    print(f"| Change failure rate | {_rate(overall.change_failure_rate)} ({_failures(overall)}) |")
    print(f"| Recovery time | {_duration(overall.median_recovery_time)} (median) |")
    if weeks:
        print("\n<details><summary>By week</summary>\n")
        print("| Week of | Deploys | Failed | CFR | Lead | Recovery |\n|---|--:|--:|--:|--:|--:|")
        for week, s in weeks.items():
            print(
                f"| {week.isoformat()} | {s.deployments} | {s.failed} "
                f"| {_rate(s.change_failure_rate)} | {_duration(s.median_lead_time)} "
                f"| {_duration(s.median_recovery_time)} |"
            )
        print("\n</details>")


def _print_json(repo: str, env: str, days: int, overall: Summary, weeks) -> None:
    print(json.dumps(export.report(repo, env, days, overall, weeks), indent=2))


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


REPORTS = {"text": _print_report, "markdown": _print_markdown, "json": _print_json}

LOCAL_DATABASE_URL = "postgresql://dora:dora@localhost:5432/dora"  # from compose.yaml


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dora",
        description="Calculate DORA metrics from a GitHub repo's deployments and pull requests.",
    )
    parser.add_argument("repo", nargs="?", help="owner/name, e.g. Shirojoufu/Service-Template")
    parser.add_argument("--repo", dest="repo_option", help=argparse.SUPPRESS)  # older spelling
    parser.add_argument(
        "--environment", default="production", help="deployment environment (default: production)"
    )
    parser.add_argument("--days", type=int, default=90, help="how far back to look (default: 90)")
    parser.add_argument(
        "--incident-label",
        metavar="LABEL",
        help="also count issues with this label as failures of the deployment they followed "
        "(default: off)",
    )
    parser.add_argument(
        "--db",
        help="Postgres URL to save results for Grafana "
        "(default: $DORA_DATABASE_URL, else the compose.yaml database)",
    )
    parser.add_argument("--no-save", action="store_true", help="only print the report")
    parser.add_argument(
        "--format",
        choices=list(REPORTS),
        default="text",
        help="report format; markdown suits a GitHub job summary (default: text)",
    )
    parser.add_argument(
        "--output", type=Path, metavar="PATH", help="also write the JSON report to this file"
    )
    parser.add_argument(
        "--badge",
        type=Path,
        metavar="PATH",
        help="also write a shields.io endpoint badge (deploys per week) to this file",
    )
    args = parser.parse_args(argv)
    args.repo = args.repo or args.repo_option
    if not args.repo:
        parser.error("give a repo, e.g. dora Shirojoufu/Service-Template")
    # Only the built-in default may be missing quietly; a URL the user chose must work.
    db_chosen = args.db or os.environ.get("DORA_DATABASE_URL")
    db = db_chosen or LOCAL_DATABASE_URL

    token = find_token()
    if token is None:
        print(
            "No GitHub token found (GITHUB_TOKEN or `gh auth login`); "
            "using the anonymous limit of 60 requests/hour.",
            file=sys.stderr,
        )

    since = datetime.now(UTC) - timedelta(days=args.days)
    try:
        with GitHub(token) as gh:
            branch = gh.default_branch(args.repo)
            deployments = gh.deployments(args.repo, args.environment, since)
            prs = gh.merged_pull_requests(args.repo, branch, since)
            incidents = (
                gh.incidents(args.repo, args.incident_label, since) if args.incident_label else []
            )
    except RepoNotFound:
        print(
            f"Repository {args.repo} not found (or it's private and your token can't see it).",
            file=sys.stderr,
        )
        return 1
    except httpx.HTTPStatusError as e:
        print(f"GitHub API error: {e.response.status_code} {e.request.url}", file=sys.stderr)
        if e.response.status_code == 403 and e.request.url.path.endswith("/issues"):
            print("--incident-label needs a token that can read issues.", file=sys.stderr)
        elif e.response.status_code in (403, 429):
            print("You've probably hit the rate limit; set GITHUB_TOKEN.", file=sys.stderr)
        return 1

    weeks = weekly(prs, deployments, incidents)
    overall = summarise(prs, deployments, incidents)
    REPORTS[args.format](args.repo, args.environment, args.days, overall, weeks)
    if args.output:
        data = export.report(args.repo, args.environment, args.days, overall, weeks)
        _write_json(args.output, data)
    if args.badge:
        _write_json(args.badge, export.badge(args.days, overall))
    if not deployments:
        sys.stdout.flush()  # keep the hint below the report
        print(
            f"\nNo finished deployments to '{args.environment}' found. Does this repo use "
            "GitHub Deployments, and is that the right environment name?",
            file=sys.stderr,
        )
    if args.no_save:
        return 0

    import psycopg

    from .store import save

    try:
        save(db, args.repo, args.environment, prs, deployments, weeks, incidents)
    except psycopg.OperationalError as e:
        sys.stdout.flush()
        if db_chosen:
            print(f"\nCouldn't save to {db.split('@')[-1]}: {e}", file=sys.stderr)
            return 1
        print(
            "\nNot saved: no database at localhost:5432. "
            "Run `docker compose up -d` to save results for Grafana.",
            file=sys.stderr,
        )
        return 0
    # Keep stdout to the report itself when it's going into a file
    out = sys.stdout if args.format == "text" else sys.stderr
    print(f"\nSaved to {db.split('@')[-1]}", file=out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
