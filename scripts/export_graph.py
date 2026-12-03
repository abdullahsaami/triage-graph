"""Export a compact graph snapshot for the static browser demo.

    python scripts/export_graph.py --db graph/support.rl --out docs/graph.json

The snapshot uses explicit fields from ``query.all_graph_data``; null values
are omitted to keep the JSON small. Counts are printed to stdout.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, Iterable, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = PROJECT_ROOT / "graph" / "support.rl"
DEFAULT_OUT = PROJECT_ROOT / "docs" / "graph.json"
RELATE_FALLBACK = Path(r"C:\Users\saami\AppData\Local\Programs\relate\relate.exe")

NODE_FIELDS: Sequence[str] = (
    "key", "label", "name", "title", "status", "severity", "verified",
    "success_count", "description", "steps", "section", "effective",
)
EDGE_FIELDS: Sequence[str] = ("source", "target", "type", "tickets", "effective")


def compact(rows: Iterable[Dict[str, Any]], fields: Sequence[str]) -> list[dict[str, Any]]:
    return [
        {field: row[field] for field in fields if row.get(field) is not None}
        for row in rows
    ]


def ensure_relate_bin() -> None:
    if not os.environ.get("RELATE_BIN") and RELATE_FALLBACK.is_file():
        os.environ["RELATE_BIN"] = str(RELATE_FALLBACK)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python scripts/export_graph.py",
        description="Write a compact JSON snapshot of the triage graph.",
    )
    parser.add_argument("--db", default=str(DEFAULT_DB), help="path to the .rl store")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="snapshot destination")
    args = parser.parse_args(argv)

    ensure_relate_bin()
    if str(PROJECT_ROOT) not in sys.path:
        sys.path.insert(0, str(PROJECT_ROOT))
    from triage_graph import query
    from triage_graph.relate import RelateError

    database = Path(args.db).expanduser()
    if not database.is_absolute():
        database = (Path.cwd() / database).resolve()
    if not database.is_file():
        print("error: store not found at %s" % database, file=sys.stderr)
        return 2

    try:
        raw = query.all_graph_data(str(database))
    except (RelateError, query.QueryError) as exc:
        print("error: could not read graph: %s" % exc, file=sys.stderr)
        return 2

    snapshot = {
        "nodes": compact(raw.get("nodes", []), NODE_FIELDS),
        "edges": compact(raw.get("edges", []), EDGE_FIELDS),
        "stats": raw.get("stats", {}),
    }
    destination = Path(args.out).expanduser()
    if not destination.is_absolute():
        destination = (Path.cwd() / destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    destination.write_text(text + "\n", encoding="utf-8")

    node_counts = Counter(node["label"] for node in snapshot["nodes"])
    edge_counts = Counter(edge["type"] for edge in snapshot["edges"])
    print("Wrote %s (%d bytes)" % (destination, destination.stat().st_size))
    print("Nodes: %d — %s" % (
        len(snapshot["nodes"]),
        ", ".join("%s %d" % item for item in sorted(node_counts.items())),
    ))
    print("Edges: %d — %s" % (
        len(snapshot["edges"]),
        ", ".join("%s %d" % item for item in sorted(edge_counts.items())),
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
