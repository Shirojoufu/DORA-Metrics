"""CLI tests: a fake GitHub client and a fake save, so no network or database."""

import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from dora_metrics import cli, store
from dora_metrics.cli import LOCAL_DATABASE_URL, main
from dora_metrics.github import RepoNotFound
from dora_metrics.models import Deployment, Incident


class FakeGitHub:
    missing = False
    deploys: list[Deployment] = []
    labels: list[str] = []

    def __init__(self, token):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def default_branch(self, repo):
        if self.missing:
            raise RepoNotFound(repo)
        return "main"

    def deployments(self, repo, environment, since):
        return self.deploys

    def merged_pull_requests(self, repo, base, since):
        return []

    def incidents(self, repo, label, since):
        self.labels.append(label)
        opened = datetime.now(UTC) - timedelta(hours=5)
        return [Incident(7, opened, opened + timedelta(hours=2))]


class FakeSave:
    def __init__(self):
        self.urls = []
        self.fail = False

    def __call__(self, db, *_):
        self.urls.append(db)
        if self.fail:
            raise psycopg.OperationalError("connection refused")


@pytest.fixture
def save(monkeypatch):
    fake = FakeSave()
    monkeypatch.setattr(cli, "GitHub", FakeGitHub)
    monkeypatch.setattr(FakeGitHub, "labels", [])
    monkeypatch.setattr(cli, "find_token", lambda: "t")
    monkeypatch.setattr(store, "save", fake)
    monkeypatch.delenv("DORA_DATABASE_URL", raising=False)
    return fake


def test_repo_as_argument_saves_to_compose_database(save, capsys):
    assert main(["acme/shop"]) == 0

    assert save.urls == [LOCAL_DATABASE_URL]
    assert "DORA metrics for acme/shop" in capsys.readouterr().out


def test_repo_option_still_works(save):
    assert main(["--repo", "acme/shop"]) == 0
    assert save.urls == [LOCAL_DATABASE_URL]


def test_no_repo_is_a_usage_error(save):
    with pytest.raises(SystemExit) as exit_:
        main([])
    assert exit_.value.code == 2


def test_default_database_down_still_prints_report(save, capsys):
    save.fail = True

    assert main(["acme/shop"]) == 0

    out, err = capsys.readouterr()
    assert "DORA metrics for acme/shop" in out
    assert "Not saved" in err


@pytest.mark.parametrize("source", ["option", "env"])
def test_chosen_database_down_is_an_error(save, monkeypatch, capsys, source):
    url = "postgresql://u:p@db.example:5432/dora"
    argv = ["acme/shop"]
    if source == "option":
        argv += ["--db", url]
    else:
        monkeypatch.setenv("DORA_DATABASE_URL", url)
    save.fail = True

    assert main(argv) == 1

    assert save.urls == [url]
    assert "Couldn't save to db.example:5432/dora" in capsys.readouterr().err


def test_missing_repo_explains_itself(save, monkeypatch, capsys):
    monkeypatch.setattr(FakeGitHub, "missing", True)

    assert main(["acme/nope"]) == 1

    assert "Repository acme/nope not found" in capsys.readouterr().err
    assert save.urls == []


def test_no_save_only_prints(save, capsys):
    assert main(["acme/shop", "--no-save"]) == 0

    assert save.urls == []
    assert "DORA metrics for acme/shop" in capsys.readouterr().out


def test_markdown_report_has_tables_and_nothing_else_on_stdout(save, monkeypatch, capsys):
    finished = datetime.now(UTC) - timedelta(days=1)
    deploy = Deployment(1, "abc", "production", finished, "success", finished)
    monkeypatch.setattr(FakeGitHub, "deploys", [deploy])

    assert main(["acme/shop", "--format", "markdown"]) == 0

    out, err = capsys.readouterr()
    assert out.startswith("### DORA metrics for acme/shop (production), last 90 days")
    assert "| Deployment frequency | 1 deploy (0.1/week) |" in out
    assert "| Week of | Deploys | Failed |" in out
    assert "Saved to" not in out and "Saved to" in err


@pytest.mark.parametrize("label", [[], ["--incident-label", ""]])  # the action passes an empty one
def test_incidents_are_off_by_default(save, label):
    assert main(["acme/shop", *label]) == 0
    assert FakeGitHub.labels == []


def test_incident_label_counts_labelled_issues(save, monkeypatch, capsys):
    finished = datetime.now(UTC) - timedelta(days=1)
    deploy = Deployment(1, "abc", "production", finished, "success", finished)
    monkeypatch.setattr(FakeGitHub, "deploys", [deploy])

    assert main(["acme/shop", "--incident-label", "incident"]) == 0

    out = capsys.readouterr().out
    assert FakeGitHub.labels == ["incident"]
    assert "1 deploy (" in out
    assert "100% (1 of 1, 1 from incidents)" in out
    assert "Recovery time          2.0h (median)" in out


def test_json_report_is_the_only_stdout_and_matches_the_output_file(
    save, monkeypatch, capsys, tmp_path
):
    finished = datetime.now(UTC) - timedelta(days=1)
    deploy = Deployment(1, "abc", "production", finished, "success", finished)
    monkeypatch.setattr(FakeGitHub, "deploys", [deploy])
    path = tmp_path / "site" / "dora.json"  # the directory doesn't exist yet

    argv = ["acme/shop", "--days", "14", "--format", "json", "--output", str(path)]
    assert main(argv) == 0

    data = json.loads(capsys.readouterr().out)
    written = json.loads(path.read_text())
    del data["generated_at"], written["generated_at"]
    assert data == written
    [week] = data.pop("weeks")
    assert data == {
        "schema_version": 1,
        "repo": "acme/shop",
        "environment": "production",
        "days": 14,
        "deployments_per_week": 0.5,
        "deployments": 1,
        "failed": 0,
        "failed_from_incidents": 0,
        "change_failure_rate": 0.0,
        "median_lead_time_hours": None,
        "median_recovery_time_hours": None,
    }
    assert (week["deployments"], week["change_failure_rate"]) == (1, 0.0)


def test_badge_is_a_shields_endpoint(save, tmp_path):
    path = tmp_path / "badge.json"

    assert main(["acme/shop", "--badge", str(path)]) == 0

    assert json.loads(path.read_text()) == {
        "schemaVersion": 1,
        "label": "deploys/week",
        "message": "0.0",
        "color": "blue",
    }
