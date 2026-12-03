"""Smoke test for the optional named-tool MCP server."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CLIENT = ROOT / "mcp" / "test_client.py"


def test_mcp_named_tools(database):
    if not CLIENT.exists():
        return  # optional component not built in this checkout
    result = subprocess.run(
        [sys.executable, str(CLIENT), "--db", database],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    for name in ("triage_ticket", "coverage_gaps", "find_similar", "list_fixes", "graph_stats", "get_ticket"):
        assert name in result.stdout
