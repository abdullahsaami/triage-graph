"""Minimal MCP server over stdio for triage-graph.

Newline-delimited JSON-RPC 2.0, Python standard library only. All graph work
is delegated to ``triage_graph.query``; there is no LLM and no API key.

Run: ``python -m mcp.server [--db graph/support.rl]``
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

# Make the project importable even if this file is launched by path.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from triage_graph import query  # noqa: E402
from triage_graph.relate import RelateError  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "triage-graph"
SERVER_VERSION = "1.0.0"
DEFAULT_DB = str(PROJECT_ROOT / "graph" / "support.rl")
FALLBACK_RELATE = r"C:\Users\saami\AppData\Local\Programs\relate\relate.exe"
MAX_LIMIT = 100


# --------------------------------------------------------------------------- #
# Tool definitions
# --------------------------------------------------------------------------- #

def _schema(
    properties: Dict[str, Dict[str, Any]], required: List[str]
) -> Dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": required,
        "additionalProperties": False,
    }


TOOLS: List[Dict[str, Any]] = [
    {
        "name": "triage_ticket",
        "description": (
            "Recommend a root cause and fix for a free-text support "
            "description (matched symptoms, causes, tickets, confidence and a "
            "runbook reference)."
        ),
        "inputSchema": _schema(
            {
                "text": {
                    "type": "string",
                    "description": "The customer's problem description.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_LIMIT,
                    "default": 8,
                    "description": "Maximum number of ranked causes to return.",
                },
            },
            ["text"],
        ),
    },
    {
        "name": "find_similar",
        "description": (
            "Find other tickets sharing a symptom, cause, product or component "
            "with the given ticket."
        ),
        "inputSchema": _schema(
            {
                "ticket": {
                    "type": "string",
                    "description": "Ticket key, for example 'TKT-1042'.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_LIMIT,
                    "default": 20,
                    "description": "Maximum number of similar tickets to return.",
                },
            },
            ["ticket"],
        ),
    },
    {
        "name": "list_fixes",
        "description": (
            "List fixes for a cause or symptom term, with steps, verification "
            "status, success count, runbook and superseding fix."
        ),
        "inputSchema": _schema(
            {
                "term": {
                    "type": "string",
                    "description": "Cause or symptom name to look up.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": MAX_LIMIT,
                    "default": 10,
                    "description": "Maximum number of fixes to return.",
                },
            },
            ["term"],
        ),
    },
    {
        "name": "coverage_gaps",
        "description": (
            "Find investigating tickets, symptoms without a verified fix, and "
            "superseded fixes."
        ),
        "inputSchema": _schema({}, []),
    },
    {
        "name": "graph_stats",
        "description": "Count nodes by label and relationships by type in the graph.",
        "inputSchema": _schema({}, []),
    },
    {
        "name": "get_ticket",
        "description": "Show one ticket and every node connected to it.",
        "inputSchema": _schema(
            {
                "key": {
                    "type": "string",
                    "description": "Exact ticket key.",
                }
            },
            ["key"],
        ),
    },
]

TOOL_BY_NAME: Dict[str, Dict[str, Any]] = {tool["name"]: tool for tool in TOOLS}


# --------------------------------------------------------------------------- #
# Argument validation and dispatch
# --------------------------------------------------------------------------- #

def validate_arguments(
    name: str, arguments: Any
) -> Dict[str, Any]:
    """Return clean arguments or raise ValueError with an actionable message."""
    spec = TOOL_BY_NAME[name]
    properties: Dict[str, Dict[str, Any]] = spec["inputSchema"]["properties"]
    required: List[str] = spec["inputSchema"]["required"]

    if arguments is None:
        arguments = {}
    if not isinstance(arguments, dict):
        raise ValueError("arguments must be a JSON object, got %s" % type(arguments).__name__)

    unknown = sorted(str(key) for key in arguments if key not in properties)
    if unknown:
        raise ValueError(
            "unknown argument(s): %s (allowed: %s)"
            % (", ".join(unknown), ", ".join(sorted(properties)) or "none")
        )

    clean: Dict[str, Any] = {}
    for key, prop in properties.items():
        if key in required and key not in arguments:
            raise ValueError("missing required argument: %s" % key)
        if key not in arguments:
            if "default" in prop:
                clean[key] = prop["default"]
            continue

        value = arguments[key]
        if prop["type"] == "string":
            if not isinstance(value, str):
                raise ValueError("%s must be a string, got %s" % (key, type(value).__name__))
            value = value.strip()
            if not value:
                raise ValueError("%s must not be empty" % key)
        elif prop["type"] == "integer":
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("%s must be an integer, got %s" % (key, type(value).__name__))
            minimum = int(prop.get("minimum", 1))
            maximum = int(prop.get("maximum", MAX_LIMIT))
            if not minimum <= value <= maximum:
                raise ValueError(
                    "%s must be between %d and %d, got %d" % (key, minimum, maximum, value)
                )
        clean[key] = value
    return clean


def _call_triage(db: str, args: Dict[str, Any]) -> Dict[str, Any]:
    return query.triage(db, args["text"], limit=args.get("limit", 8))


def _call_similar(db: str, args: Dict[str, Any]) -> Dict[str, Any]:
    return query.similar(db, args["ticket"], limit=args.get("limit", 20))


def _call_fixes(db: str, args: Dict[str, Any]) -> Dict[str, Any]:
    return query.fixes_for(db, args["term"], limit=args.get("limit", 10))


def _call_gaps(db: str, args: Dict[str, Any]) -> Dict[str, Any]:
    return query.gaps(db)


def _call_stats(db: str, args: Dict[str, Any]) -> Dict[str, Any]:
    return query.stats(db)


def _call_ticket(db: str, args: Dict[str, Any]) -> Dict[str, Any]:
    return query.ticket(db, args["key"])


HANDLERS: Dict[str, Callable[[str, Dict[str, Any]], Dict[str, Any]]] = {
    "triage_ticket": _call_triage,
    "find_similar": _call_similar,
    "list_fixes": _call_fixes,
    "coverage_gaps": _call_gaps,
    "graph_stats": _call_stats,
    "get_ticket": _call_ticket,
}


# --------------------------------------------------------------------------- #
# JSON-RPC helpers
# --------------------------------------------------------------------------- #

def rpc_result(message_id: Any, result: Dict[str, Any]) -> Dict[str, Any]:
    return {"jsonrpc": "2.0", "id": message_id, "result": result}


def rpc_error(message_id: Any, code: int, message: str) -> Dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": message_id,
        "error": {"code": code, "message": message},
    }


def tool_result(payload: str, is_error: bool = False) -> Dict[str, Any]:
    result: Dict[str, Any] = {"content": [{"type": "text", "text": payload}]}
    if is_error:
        result["isError"] = True
    return result


def tool_error(name: str, message: str) -> Dict[str, Any]:
    payload = json.dumps({"tool": name, "error": message}, ensure_ascii=False)
    return tool_result(payload, is_error=True)


def handle_tools_call(db: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Return an MCP tool result (never a JSON-RPC envelope)."""
    name = str(params.get("name"))
    if name not in HANDLERS:
        return tool_error(name, "unknown tool; available: %s" % ", ".join(sorted(HANDLERS)))

    try:
        args = validate_arguments(name, params.get("arguments", {}))
    except ValueError as exc:
        return tool_error(name, "invalid arguments: %s" % exc)

    try:
        result = HANDLERS[name](db, args)
    except (RelateError, query.QueryError, OSError, ValueError) as exc:
        return tool_error(name, "%s: %s" % (type(exc).__name__, exc))
    except Exception as exc:  # keep the protocol alive on unexpected failures
        print("mcp.server: unhandled error in %s: %r" % (name, exc), file=sys.stderr)
        return tool_error(name, "unexpected %s: %s" % (type(exc).__name__, exc))

    return tool_result(json.dumps(result, ensure_ascii=False, indent=2))


def dispatch(db: str, message: Any) -> Optional[Dict[str, Any]]:
    """Return one response, or None for notifications (no reply on stdout)."""
    if not isinstance(message, dict):
        return rpc_error(None, -32600, "Invalid Request: expected a JSON object")

    method = message.get("method")
    if method == "notifications/initialized":
        return None
    if "id" not in message:  # JSON-RPC notification
        return None

    message_id = message["id"]
    if method == "initialize":
        return rpc_result(
            message_id,
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
            },
        )
    if method == "tools/list":
        return rpc_result(message_id, {"tools": TOOLS})
    if method == "tools/call":
        params = message.get("params", {})
        if not isinstance(params, dict):
            return rpc_error(
                message_id,
                -32602,
                "Invalid params: expected an object with 'name' and 'arguments'",
            )
        name = params.get("name")
        if not isinstance(name, str) or not name:
            return rpc_error(
                message_id, -32602, "Invalid params: 'name' must be a non-empty string"
            )
        return rpc_result(message_id, handle_tools_call(db, params))
    return rpc_error(message_id, -32601, "Method not found: %s" % method)


# --------------------------------------------------------------------------- #
# Process plumbing
# --------------------------------------------------------------------------- #

def ensure_relate_bin() -> None:
    """Honor RELATE_BIN, falling back to the known local install if present."""
    if os.environ.get("RELATE_BIN"):
        return
    candidates = (
        Path(FALLBACK_RELATE),
        Path.home() / "AppData" / "Local" / "Programs" / "relate" / "relate.exe",
    )
    for candidate in candidates:
        if candidate.is_file():
            os.environ["RELATE_BIN"] = str(candidate)
            return


def configure_streams() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def write_line(message: Dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="triage-graph named-tool MCP server (stdio)")
    parser.add_argument(
        "--db",
        default=DEFAULT_DB,
        help="Relate database path (default: %s)" % DEFAULT_DB,
    )
    args = parser.parse_args(argv)

    ensure_relate_bin()
    configure_streams()
    db = str(Path(args.db).expanduser())
    if not Path(db).exists():
        print("mcp.server: database not found: %s" % db, file=sys.stderr)

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError as exc:
            write_line(rpc_error(None, -32700, "Parse error: %s" % exc.msg))
            continue

        try:
            response = dispatch(db, message)
        except Exception as exc:
            message_id = message.get("id") if isinstance(message, dict) else None
            print("mcp.server: internal error: %r" % exc, file=sys.stderr)
            response = rpc_error(message_id, -32603, "Internal error: %s" % exc)
        if response is not None:
            write_line(response)
    return 0


if __name__ == "__main__":
    sys.exit(main())
