# dora-metrics

> A command-line tool that reads a GitHub repo's deployments and pull requests,
> calculates the four DORA metrics, and charts them in Grafana.

## What it measures

| Metric | Definition |
|---|---|
| **Deployment frequency** | Successful deployments to an environment, per week |
| **Lead time for changes** | From a merged PR's first commit to the first successful deployment that finished after the merge |
| **Change failure rate** | Deployments that ended in `failure` or `error`, divided by all finished deployments |
| **Recovery time** | From a failed deployment to the next successful one in the same environment. A run of consecutive failures counts once, from the first failure ("failed deployment recovery time" in DORA's 2023 definitions). |

With [`--incident-label`](#incidents), issues labelled as incidents count towards
the last two as well.

All four come from the GitHub [Deployments API](https://docs.github.com/en/rest/deployments/deployments)
plus merged pull requests. The definitions live in one place,
[src/dora_metrics/metrics.py](src/dora_metrics/metrics.py), as pure functions
with their own tests. Everything else only fetches, stores or charts.

## Example: vercel/next.js

Next.js publishes a canary release to npm most days, and each publish is
recorded as a GitHub Deployment to `release-canary`. For a library, a release
is the deployment, so lead time here runs from a merged PR's first commit to
the canary that ships it. (Its `Production` environment only had 3
deployments in this window.)

```
$ uv run dora vercel/next.js --environment release-canary
DORA metrics for vercel/next.js (release-canary), last 90 days

  Deployment frequency   124 deploys (9.6/week)
  Lead time for changes  30.2h (median)
  Change failure rate    2% (2 of 126)
  Recovery time          10.1h (median)

  Week of      Deploys  Failed   CFR    Lead  Recovery
  2026-07-20         3       0    0%   27.3h         -
  2026-07-27         8       1   11%   28.4h         -
  2026-08-03        10       1    9%   28.5h     10.1h
  2026-08-10        12       0    0%   30.8h         -
  ...
  2026-10-12         9       0    0%   25.9h         -
  2026-10-19         4       0    0%   45.2h         -

Saved to localhost:5432/dora
```

![DORA dashboard in Grafana for vercel/next.js release-canary](docs/dashboard.png)

In short: about 1.4 releases a day, 2 of 126 failed, and each failure was
followed by a successful canary 14.0h and 6.1h later. The run took about 10
minutes and roughly 1,300 API requests, mostly one per merged PR (1,166 of
them) to find its first commit.

## Quick start

Requires [uv](https://docs.astral.sh/uv/) and Docker.

```
uv sync
docker compose up -d
uv run dora owner/name
```

That prints the report and saves it to the compose database. Open
<http://localhost:3000> to see it charted: the DORA dashboard is the home page,
with a dropdown per repo and environment. Run the command again at any time. It
upserts, so overlapping windows don't duplicate anything.

#### Upgrading Postgres

Each major version of Postgres gets its own volume, so a new one starts with an
empty database and running `dora` fills it with the last `--days` days. The old
volume is left alone. To bring older history across from Postgres 18, do this
before running `dora` against the new database:

```
docker compose up -d --wait postgres
docker run -d --rm --name dora-old -v dora-metrics_postgres-data:/var/lib/postgresql postgres:18-alpine
docker exec dora-old pg_isready -U dora   # repeat until it accepts connections
docker exec dora-old pg_dump -U dora dora | docker compose exec -T postgres psql -U dora dora
docker stop dora-old
```

The volume's prefix is the folder you cloned into, so check `docker volume ls` if
yours isn't `dora-metrics`.

Without Docker it still works: the report prints, plus a note that nothing was
saved.

### Options

| Option | Default | |
|---|---|---|
| `owner/name` | required | The repo (`--repo owner/name` also works) |
| `--environment` | `production` | Deployment environment to measure |
| `--days` | `90` | How far back to look |
| `--incident-label` | off | Also count issues with this label as failures (see [Incidents](#incidents)) |
| `--db` | `$DORA_DATABASE_URL`, else the compose database | Postgres URL. If you set one, failing to save is an error. |
| `--no-save` | off | Only print the report |
| `--format` | `text` | `markdown` prints tables, e.g. for a GitHub job summary; `json` prints the [JSON report](#json-report-and-badge) |
| `--output` | off | Also write the JSON report to this file |
| `--badge` | off | Also write a shields.io badge to this file |

To set `DORA_DATABASE_URL`: `export DORA_DATABASE_URL=...` in bash, or
`$env:DORA_DATABASE_URL = "..."` in PowerShell.

### Incidents

A deployment that succeeds but breaks something isn't a failed deployment to
GitHub. If you open an issue when that happens, give it a label and pass it:

```
uv run dora owner/name --incident-label incident
```

Each labelled issue is blamed on the last successful deployment that finished
before the issue was opened.

- **Change failure rate:** that deployment counts as failed, once, however many
  incidents it caused. It still counts towards deployment frequency.
- **Recovery time:** each closed incident adds the time from opening the issue to
  closing it. Open incidents don't add one yet.

The report shows how many failures came from incidents. The label isn't tied to
an environment, so in a repo with several, use a label per environment.

### JSON report and badge

`--format json` prints the report as JSON, and `--output report.json` writes it to
a file alongside whichever format is printed:

```json
{
  "schema_version": 1,
  "generated_at": "2026-10-22T07:00:00Z",
  "repo": "owner/name",
  "environment": "production",
  "days": 90,
  "deployments_per_week": 3.5,
  "deployments": 45,
  "failed": 2,
  "failed_from_incidents": 1,
  "change_failure_rate": 0.0435,
  "median_lead_time_hours": 30.2,
  "median_recovery_time_hours": 10.1,
  "weeks": [{ "week": "2026-10-19", "deployments": 4, "...": "..." }]
}
```

Each week has the same fields from `deployments` to `median_recovery_time_hours`.
A metric with nothing to measure is `null`. `schema_version` goes up only if a
field is renamed, removed or changes meaning.

`--badge badge.json` writes a [shields.io endpoint](https://shields.io/badges/endpoint-badge)
file showing deploys per week. Publish it somewhere public, such as GitHub Pages,
then point a badge at it:

```
https://img.shields.io/endpoint?url=https://owner.github.io/name/badge.json
```

### Authentication

The tool uses `GITHUB_TOKEN` if set, otherwise the GitHub CLI's token if you've
run `gh auth login`. Without either it falls back to GitHub's anonymous limit of
60 requests an hour, which is only enough for small repos. Each deployment costs
one extra request (its statuses) and each merged PR one more (its commits).
`--incident-label` adds one request per 100 labelled issues.

## GitHub Action

To get the report in a repo's Actions tab without running Grafana, add a
workflow. The report lands in the job summary:

```yaml
name: DORA report
on:
  schedule:
    - cron: "0 7 * * 1" # Mondays
  workflow_dispatch:

permissions:
  contents: read
  deployments: read
  pull-requests: read

jobs:
  report:
    runs-on: ubuntu-24.04
    steps:
      - uses: Shirojoufu/DORA-Metrics@main
        with:
          environment: production # the default; also repo, days, incident-label, output, badge, token
```

To use `incident-label`, add `issues: read` to the permissions.

The `output` and `badge` inputs write the [JSON report and badge](#json-report-and-badge)
to a path, for a later step to upload or publish. The four headline values are
also step outputs: `deployments-per-week`, `lead-time-hours`,
`change-failure-rate` (0 to 1) and `recovery-time-hours`. They are empty when
there was nothing to measure.

It defaults to the repo it runs in, with the job's own token. This repo runs it
weekly against [Service-Template](https://github.com/Shirojoufu/Service-Template)
in [dora-report.yml](.github/workflows/dora-report.yml).

## Recording deployments

The metrics need a repo to create GitHub Deployments. The simplest way in GitHub
Actions is to give the job that deploys an `environment`. GitHub then records a
Deployment, and its success or failure, every time the job runs:

```yaml
jobs:
  deploy:
    runs-on: ubuntu-24.04
    environment: production
    steps:
      - ...
```

Many hosting integrations (Vercel, Netlify, Heroku) record Deployments too.

## Design

```mermaid
flowchart LR
    gh[(GitHub API)] -->|deployments, statuses,<br/>merged PRs, commits| client[github.py]
    client --> metrics["metrics.py<br/>(pure functions)"]
    metrics --> cli["dora CLI<br/>prints a report"]
    metrics --> store[store.py] --> pg[(Postgres)] --> grafana[Grafana]
```

- **Metrics are calculated once, in Python.** Postgres stores each lead time,
  recovery and weekly summary as rows, and the dashboard's SQL only aggregates
  them. A definition can't drift between the CLI and the chart.
- **Dashboard as code.** [grafana/build_dashboard.py](grafana/build_dashboard.py)
  generates the dashboard JSON so the SQL stays readable. CI fails if the
  committed JSON doesn't match the generator.
- **GitHub marks old successes `inactive`.** When a newer deployment succeeds,
  earlier ones get a later `inactive` status. The client uses the newest
  *finished* status (`success`, `failure` or `error`), otherwise most past
  successes would disappear.
- **Paging stops early.** GitHub returns newest first, so the client stops as
  soon as it passes the start of the window instead of reading the whole
  history.

## Known simplifications

- **PRs are matched to deployments by time, not by commit.** A PR counts as
  shipped by the first successful deployment that finished after its merge.
  This is right for a repo that deploys `main`, but would be wrong for one that
  deploys from release branches or holds changes back.
- **Incidents are matched to deployments by time, and only if you label them.**
  Without `--incident-label`, a deployment that succeeded but broke something
  isn't counted. With it, the blame goes to the latest deployment before the
  issue was opened, which is wrong for a fault that went unnoticed for several
  deployments.
- **"First commit" uses the commit's author date.** Rebasing keeps the original
  author date, so lead time includes time a branch spent waiting before its PR
  was opened. That's the usual DORA reading ("commit to production"), but it's
  longer than "PR opened to production".

## Prior art

DORA tooling already exists, and for a whole engineering org one of these is
probably the better fit:

- [Four Keys](https://github.com/dora-team/fourkeys), Google's original
  open-source pipeline (webhooks into BigQuery on GCP). Now archived.
- [Apache DevLake](https://devlake.apache.org/docs/DORA), a full
  engineering-metrics platform with a DORA dashboard in a bundled Grafana. It
  reads GitHub, GitLab, Jenkins, Jira and more, with configurable rules for
  what counts as a deployment or an incident.
- [Middleware](https://github.com/middlewarehq/middleware), an open-source DORA
  app with its own UI, sync server, Postgres and Redis.
- Commercial tools such as Sleuth, LinearB and Swarmia, and the DORA reports
  built into GitLab.

This project is deliberately smaller. It reads one source, GitHub Deployments
plus merged PRs. It runs as a single command or one workflow step, with no
service to host, and keeps the metric definitions in one short file you can
read in a few minutes. It suits a team that already records Deployments and
wants the numbers this week, not a platform rollout.

## Development

```
uv run pytest            # unit tests; Postgres test skipped
docker compose up -d postgres
DORA_TEST_DATABASE_URL=postgresql://dora:dora@localhost:5432/dora uv run pytest
uv run ruff check && uv run ruff format --check
```

These are bash. In PowerShell, set the variable on its own line first
(`$env:DORA_TEST_DATABASE_URL = "postgresql://dora:dora@localhost:5432/dora"`)
and run the two ruff commands separately.
