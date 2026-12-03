"""CLI smoke tests: commands return useful text and valid JSON."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*arguments):
    return subprocess.run(
        [sys.executable, "-m", "triage_graph", *arguments],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )


def test_build_json(database):
    result = run("build", "--db", database, "--json")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["Ticket"] == 68
    assert payload["database_edges"]["DOCUMENTED_IN"] == 12


def test_triage_json(database):
    result = run("triage", "login", "loop", "--db", database, "--json")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["causes"][0]["name"] == "expired session cookie"


def test_human_readable_commands(database):
    for arguments, expected in (
        (("triage", "webhook retries", "--db", database), "webhook signature mismatch"),
        (("similar", "T-1001", "--db", database), "T-1002"),
        (("fix", "expired session cookie", "--db", database), "fix:F-001"),
        (("gaps", "--db", database), "Unresolved tickets"),
        (("stats", "--db", database), "Relationships"),
        (("ticket", "T-1001", "--db", database), "T-1001"),
    ):
        result = run(*arguments)
        assert result.returncode == 0, result.stderr
        assert expected in result.stdout


def test_missing_database_exits_two(tmp_path):
    result = run("stats", "--db", str(tmp_path / "missing.rl"))
    assert result.returncode == 2
    assert "error" in result.stderr.lower()


def test_no_arguments_exits_two():
    result = run()
    assert result.returncode == 2
