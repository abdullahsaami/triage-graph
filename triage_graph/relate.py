"""Small wrapper around the documented Relate CLI.

Runtime needs only the Python standard library. The CLI is the integration
point; no Python driver is required.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Sequence

INSTALL_HINT = (
    "the relate CLI was not found; install it with "
    "https://relatedb.ai/install.ps1 (Windows) or "
    "https://relatedb.ai/install.sh (macOS/Linux), or set RELATE_BIN"
)


class RelateError(RuntimeError):
    pass


def find_relate() -> str:
    override = os.environ.get("RELATE_BIN")
    if override:
        return override
    found = shutil.which("relate")
    if found:
        return found
    candidates = (
        Path.home() / ".local" / "bin" / "relate",
        Path.home() / ".local" / "bin" / "relate.exe",
        Path.home() / "AppData" / "Local" / "Programs" / "relate" / "relate.exe",
    )
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    raise RelateError(INSTALL_HINT)


def _run(
    database: str,
    statement: str,
    payload: Optional[Dict[str, object]] = None,
    read_only: bool = False,
    timeout: int = 300,
) -> str:
    relate = find_relate()
    database_path = str(Path(database).expanduser())
    with tempfile.NamedTemporaryFile(
        "w", suffix=".json", delete=False, encoding="utf-8"
    ) as handle:
        json.dump(payload or {}, handle)
        params_path = handle.name

    command = [
        relate,
        "--database",
        database_path,
        "--mode",
        "json",
        "--max-rows",
        "0",
        "--fetch-params",
        "payload=" + params_path,
    ]
    if read_only:
        command.append("--read-only")
    command.append(statement)

    try:
        process = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout,
            env=dict(os.environ, RELATE_TELEMETRY="0"),
        )
    except subprocess.TimeoutExpired as exc:
        raise RelateError("relate command timed out after %ss" % timeout) from exc
    finally:
        try:
            os.unlink(params_path)
        except OSError:
            pass

    if process.returncode != 0:
        message = process.stderr.strip() or process.stdout.strip()
        try:
            parsed = json.loads(process.stdout)
            if isinstance(parsed, dict) and isinstance(parsed.get("error"), dict):
                message = parsed["error"].get("message", message)
        except (ValueError, TypeError):
            pass
        raise RelateError(
            "relate exited %s: %s" % (process.returncode, message or "unknown error")
        )
    return process.stdout


def run_query(
    database: str,
    statement: str,
    payload: Optional[Dict[str, object]] = None,
    read_only: bool = True,
    timeout: int = 300,
) -> List[Dict[str, object]]:
    """Run one read statement and return its rows as plain dicts."""
    raw = _run(database, statement, payload=payload, read_only=read_only, timeout=timeout)
    result = None
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            candidate = json.loads(line)
        except ValueError as exc:
            raise RelateError("could not parse relate JSON output: %s" % line[:200]) from exc
        if isinstance(candidate, dict) and "data" in candidate:
            result = candidate
    if result is None:
        raise RelateError("relate returned no JSON data object")
    data = result.get("data", [])
    if not isinstance(data, list):
        raise RelateError("unexpected relate data shape: %r" % (data,))
    return data


def run_script(
    database: str,
    statements: Sequence[str],
    payload: Optional[Dict[str, object]] = None,
    timeout: int = 600,
) -> None:
    """Run several statements in one writable CLI invocation."""
    script = ";\n".join(statement.strip().rstrip(";") for statement in statements)
    _run(database, script, payload=payload, read_only=False, timeout=timeout)
