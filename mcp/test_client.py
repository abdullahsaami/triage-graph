"""Tiny stdlib smoke test for mcp.server.

Spawns the server over stdio, performs initialize -> tools/list -> two
tools/call requests, and prints the parsed results. Every line read from the
server's stdout must be a JSON-RPC response, which also proves there is no
stdout pollution.

Run: ``python mcp/test_client.py``
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional

ROOT = Path(__file__).resolve().parent.parent
DATABASE = ROOT / "graph" / "support.rl"
FALLBACK_RELATE = r"C:\Users\saami\AppData\Local\Programs\relate\relate.exe"
EXPECTED_TOOLS = [
    "triage_ticket",
    "find_similar",
    "list_fixes",
    "coverage_gaps",
    "graph_stats",
    "get_ticket",
]


def child_env() -> Dict[str, str]:
    env = os.environ.copy()
    env.setdefault("PYTHONUNBUFFERED", "1")
    env.setdefault("PYTHONIOENCODING", "utf-8")
    if not env.get("RELATE_BIN") and Path(FALLBACK_RELATE).is_file():
        env["RELATE_BIN"] = FALLBACK_RELATE
    return env


def send(proc: subprocess.Popen, message: Dict[str, Any]) -> None:
    assert proc.stdin is not None
    proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
    proc.stdin.flush()


def request(proc: subprocess.Popen, message_id: int, method: str, params: Any = None) -> Dict[str, Any]:
    message: Dict[str, Any] = {"jsonrpc": "2.0", "id": message_id, "method": method}
    if params is not None:
        message["params"] = params
    send(proc, message)
    assert proc.stdout is not None
    line = proc.stdout.readline()
    if not line:
        raise RuntimeError("server closed stdout before replying to %s" % method)
    response = json.loads(line)  # fails loudly on any stdout pollution
    if response.get("id") != message_id:
        raise RuntimeError(
            "unexpected response id %r (expected %r); stdout line: %s"
            % (response.get("id"), message_id, line.strip())
        )
    if "error" in response:
        raise RuntimeError("%s failed: %s" % (method, response["error"]))
    return response


def result_text(response: Dict[str, Any]) -> str:
    return str(response["result"]["content"][0]["text"])


def main() -> int:
    command = [sys.executable, "-m", "mcp.server", "--db", str(DATABASE)]
    with tempfile.TemporaryFile("w+", encoding="utf-8") as stderr_file:
        proc = subprocess.Popen(
            command,
            cwd=str(ROOT),
            env=child_env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=stderr_file,
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        try:
            init = request(
                proc,
                1,
                "initialize",
                {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "test_client", "version": "1.0.0"},
                },
            )
            send(proc, {"jsonrpc": "2.0", "method": "notifications/initialized"})

            listed = request(proc, 2, "tools/list")
            tools = listed["result"]["tools"]
            names = [tool["name"] for tool in tools]

            triage_response = request(
                proc,
                3,
                "tools/call",
                {"name": "triage_ticket", "arguments": {"text": "login loop"}},
            )
            gaps_response = request(
                proc, 4, "tools/call", {"name": "coverage_gaps", "arguments": {}}
            )

            print("=== initialize ===")
            print(json.dumps(init["result"], indent=2, ensure_ascii=False))
            print("=== tools/list ===")
            print("tools: %s" % ", ".join(names))
            for tool in tools:
                print("  - %s%s" % (tool["name"], json.dumps(tool["inputSchema"])))
            print("=== tools/call triage_ticket ===")
            triage = json.loads(result_text(triage_response))
            print(json.dumps(triage, indent=2, ensure_ascii=False))
            print("=== tools/call coverage_gaps ===")
            gaps = json.loads(result_text(gaps_response))
            print(json.dumps(gaps, indent=2, ensure_ascii=False))

            assert init["result"]["protocolVersion"] == "2024-11-05"
            assert init["result"]["capabilities"] == {"tools": {}}
            assert names == EXPECTED_TOOLS, names
            assert not triage_response.get("isError"), result_text(triage_response)
            assert triage["query"] == "login loop"
            assert triage["counts"]["tickets"] > 0
            assert not gaps_response.get("isError"), result_text(gaps_response)
            assert "counts" in gaps
            print("PASS: 4 JSON-RPC responses parsed; no stdout pollution")
        finally:
            if proc.stdin is not None:
                try:
                    proc.stdin.close()
                except OSError:
                    pass
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            stderr_file.seek(0)
            server_stderr = stderr_file.read().strip()
            print("=== server stderr ===")
            print(server_stderr or "(empty)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
