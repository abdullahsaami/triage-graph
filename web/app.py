"""Small stdlib HTTP server for the triage-graph browser explorer.

    python -m web.app [--db graph/support.rl] [--port 8765]

The server only reads the Relate store through ``triage_graph.query``; every
query response is plain JSON so the same endpoints can be used by scripts.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import parse_qs, unquote, urlsplit

PROJECT_ROOT = Path(__file__).resolve().parent.parent
WEB_ROOT = Path(__file__).resolve().parent
DEFAULT_DB = PROJECT_ROOT / "graph" / "support.rl"
RELATE_FALLBACK = Path(r"C:\Users\saami\AppData\Local\Programs\relate\relate.exe")
STATIC_SUFFIXES = {".html", ".css", ".js", ".json", ".svg", ".ico", ".png", ".txt"}


def ensure_relate_bin() -> None:
    """Use the locally installed CLI when RELATE_BIN was not supplied."""
    if not os.environ.get("RELATE_BIN") and RELATE_FALLBACK.is_file():
        os.environ["RELATE_BIN"] = str(RELATE_FALLBACK)


def resolve_database(value: str) -> Path:
    path = Path(value).expanduser()
    return path if path.is_absolute() else (Path.cwd() / path).resolve()


class ApiError(Exception):
    def __init__(self, status: int, message: str, code: Optional[str] = None) -> None:
        super().__init__(message)
        self.status = status
        self.message = message
        self.code = code or HTTPStatus(status).phrase.lower().replace(" ", "_")


class Handler(BaseHTTPRequestHandler):
    server_version = "triage-graph-web/1.0"
    sys_version = ""

    # Injected by main() before serve_forever().
    db_path: Path = DEFAULT_DB

    def log_message(self, fmt: str, *args: Any) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    # ------------------------------------------------------------------ output

    def _send_bytes(self, status: int, body: bytes, content_type: str,
                    cache: str = "no-store") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'",
        )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
        body = json.dumps(payload, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def _error(self, error: ApiError) -> None:
        self._send_json(error.status, {"error": error.message, "code": error.code})

    # ------------------------------------------------------------------ routing

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._dispatch()

    def do_HEAD(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._dispatch()

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._error(ApiError(405, "Only GET and HEAD requests are supported."))

    def _dispatch(self) -> None:
        parsed = urlsplit(self.path)
        try:
            if parsed.path.startswith("/api/"):
                self._handle_api(parsed.path, parse_qs(parsed.query, keep_blank_values=True))
            else:
                self._serve_static(parsed.path)
        except ApiError as exc:
            self._error(exc)
        except BrokenPipeError:
            pass
        except Exception as exc:  # keep the server alive and return a JSON error
            self._error(ApiError(500, "Internal server error: %s" % exc, "internal_error"))

    def _require_db(self) -> str:
        if not self.db_path.is_file():
            raise ApiError(
                503,
                "Store not found at %s. Build it first with: "
                "python -m triage_graph build --db %s" % (self.db_path, self.db_path),
                "store_missing",
            )
        return str(self.db_path)

    @staticmethod
    def _param(params: Dict[str, Any], name: str) -> str:
        values = params.get(name)
        value = values[0].strip() if values else ""
        if not value:
            raise ApiError(400, "Missing required query parameter '%s'." % name, "bad_request")
        return value

    def _handle_api(self, path: str, params: Dict[str, Any]) -> None:
        from triage_graph import query
        from triage_graph.relate import RelateError

        try:
            if path == "/api/graph":
                payload: Dict[str, Any] = query.all_graph_data(self._require_db())
            elif path == "/api/triage":
                payload = query.triage(self._require_db(), self._param(params, "q"), limit=8)
            elif path == "/api/similar":
                payload = query.similar(self._require_db(), self._param(params, "ticket"), limit=20)
            elif path == "/api/fix":
                payload = query.fixes_for(self._require_db(), self._param(params, "term"), limit=10)
            elif path == "/api/gaps":
                payload = query.gaps(self._require_db())
            elif path == "/api/ticket":
                payload = query.ticket(self._require_db(), self._param(params, "key"))
            elif path == "/api/stats":
                payload = query.stats(self._require_db())
            else:
                raise ApiError(
                    404,
                    "Unknown endpoint %s. Try /api/graph, /api/triage, /api/similar, "
                    "/api/fix, /api/gaps, /api/ticket or /api/stats." % path,
                    "not_found",
                )
        except query.NotFound as exc:
            raise ApiError(404, str(exc), "not_found") from exc
        except query.QueryError as exc:
            raise ApiError(400, str(exc), "query_error") from exc
        except RelateError as exc:
            raise ApiError(502, "Relate query failed: %s" % exc, "relate_error") from exc
        except FileNotFoundError as exc:
            raise ApiError(503, "Store not found: %s" % exc, "store_missing") from exc
        self._send_json(200, payload)

    # ------------------------------------------------------------------ static

    def _serve_static(self, path: str) -> None:
        requested = unquote(urlsplit(path).path)
        if requested in ("", "/"):
            requested = "/index.html"
        candidate = (WEB_ROOT / requested.lstrip("/")).resolve()
        try:
            candidate.relative_to(WEB_ROOT)
        except ValueError as exc:
            raise ApiError(403, "Path outside the web directory is not allowed.", "forbidden") from exc
        if candidate.suffix.lower() not in STATIC_SUFFIXES:
            raise ApiError(404, "Not a served static file.", "not_found")
        if not candidate.is_file():
            raise ApiError(404, "File not found: %s" % requested, "not_found")
        content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
        if content_type.startswith("text/") or content_type in (
            "application/javascript", "application/json",
        ):
            content_type += "; charset=utf-8"
        self._send_bytes(200, candidate.read_bytes(), content_type, cache="no-cache")


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m web.app",
        description="Serve the triage-graph explorer and read-only JSON API.",
    )
    parser.add_argument("--db", default=str(DEFAULT_DB), help="path to the .rl store")
    parser.add_argument("--port", type=int, default=8765, help="listen port (default 8765)")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    args = parser.parse_args(argv)

    ensure_relate_bin()
    database = resolve_database(args.db)
    if not database.is_file():
        print(
            "error: store not found at %s\n"
            "Build it first: python -m triage_graph build --db %s" % (database, database),
            file=sys.stderr,
        )
        return 2

    ThreadingHTTPServer.daemon_threads = True
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    Handler.db_path = database  # read by every request handler
    print("Serving triage-graph at http://%s:%d/" % (args.host, args.port))
    print("Store: %s" % database)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping.", file=sys.stderr)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
