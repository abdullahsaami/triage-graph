"""CLI for triage-graph: build the store and query it."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict

from . import query
from .dataset import build_graph, load_dataset
from .load import DEFAULT_DATABASE, load_graph
from .relate import RelateError

DATASET = Path(__file__).resolve().parent.parent / "data" / "tickets.json"


def _print_json(payload: Dict[str, object]) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=False))


def _table(rows, columns, headers=None):
    if not rows:
        print("  (none)")
        return
    headers = headers or columns
    widths = [len(str(header)) for header in headers]
    for row in rows:
        for index, column in enumerate(columns):
            widths[index] = max(widths[index], len(str(row.get(column, ""))))
    print("  " + "  ".join(str(header).ljust(widths[i]) for i, header in enumerate(headers)))
    for row in rows:
        print("  " + "  ".join(str(row.get(column, "")).ljust(widths[i]) for i, column in enumerate(columns)))


def build_command(args: argparse.Namespace) -> int:
    data = load_dataset(args.dataset or DATASET)
    summary = load_graph(build_graph(data), args.db)
    if args.json:
        _print_json(summary)
        return 0
    print("Built Relate graph from %s" % (args.dataset or DATASET))
    print("  tickets %s, symptoms %s, causes %s, fixes %s, docs %s" % (
        summary.get("Ticket"), summary.get("Symptom"), summary.get("Cause"),
        summary.get("Fix"), summary.get("Doc"),
    ))
    print("  relationships: %s" % ", ".join(
        "%s %s" % (key.replace("edge:", ""), value)
        for key, value in sorted(summary.items()) if key.startswith("edge:")
    ))
    print("  database %s" % summary["database"])
    return 0


def triage_command(args: argparse.Namespace) -> int:
    result = query.triage(args.db, args.text, limit=args.limit)
    if args.json:
        _print_json(result)
        return 0
    print("Query: %s" % result["query"])
    if result.get("message"):
        print(result["message"])
        return 0
    print("Matched: %s" % (", ".join(str(row["name"]) for row in result["matched_symptoms"]) or "none"))
    for cause in result["causes"]:
        print("\nCause: %s  (%s tickets, confidence %.0f%%)" % (
            cause["name"], cause["ticket_count"], float(cause["confidence"]) * 100
        ))
        fix = cause.get("recommended_fix")
        if fix:
            print("  Fix: %s" % fix["title"])
            print("  Verified: %s  |  successes: %s  |  team: %s" % (
                "yes" if fix["verified"] else "no", fix["success_count"], cause["team"]
            ))
            if fix.get("superseded_by"):
                print("  WARNING: superseded by %s" % fix["superseded_by"])
            if fix.get("alternative_fixes"):
                print("  Alternatives: %s" % ", ".join(fix["alternative_fixes"]))
    recommendation = result.get("recommendation")
    if recommendation:
        doc = recommendation.get("doc")
        print("\nRecommendation: %s -> %s" % (recommendation["cause"], recommendation["fix"]["title"] if recommendation["fix"] else "no verified fix"))
        if doc:
            print("  Runbook: %s (%s)" % (doc["title"], doc["section"]))
    print("\nTickets considered: %s" % result["counts"]["tickets"])
    return 0


def similar_command(args: argparse.Namespace) -> int:
    result = query.similar(args.db, args.ticket, limit=args.limit)
    if args.json:
        _print_json(result)
        return 0
    print("Tickets similar to %s:" % args.ticket)
    _table(result["similar"], ["key", "title", "status", "shared"])
    return 0


def fix_command(args: argparse.Namespace) -> int:
    result = query.fixes_for(args.db, args.term, limit=args.limit)
    if args.json:
        _print_json(result)
        return 0
    if result.get("message"):
        print(result["message"])
        return 0
    print("Fixes for '%s':" % args.term)
    _table(result["fixes"], ["key", "title", "verified", "success_count", "superseded_by", "doc"])
    return 0


def gaps_command(args: argparse.Namespace) -> int:
    result = query.gaps(args.db)
    if args.json:
        _print_json(result)
        return 0
    print("Unresolved tickets: %s" % len(result["unresolved_tickets"]))
    _table(result["unresolved_tickets"], ["key", "title", "severity", "created"])
    print("\nSymptoms without a verified fix: %s" % len(result["symptoms_without_verified_fix"]))
    _table(result["symptoms_without_verified_fix"], ["key", "name"])
    print("\nSuperseded fixes: %s" % len(result["superseded_fixes"]))
    _table(result["superseded_fixes"], ["old", "new", "title", "effective"])
    return 0


def stats_command(args: argparse.Namespace) -> int:
    result = query.stats(args.db)
    if args.json:
        _print_json(result)
        return 0
    print("Nodes:")
    _table([{"label": key, "count": value} for key, value in sorted(result["nodes"].items())], ["label", "count"])
    print("Relationships:")
    _table([{"type": key, "count": value} for key, value in sorted(result["edges"].items())], ["type", "count"])
    return 0


def ticket_command(args: argparse.Namespace) -> int:
    result = query.ticket(args.db, args.ticket)
    if args.json:
        _print_json(result)
        return 0
    print("%s — %s" % (result["key"], result["title"]))
    print("  status: %s | severity: %s | created: %s | tier: %s | channel: %s" % (
        result["status"], result["severity"], result["created"], result["tier"], result["channel"]
    ))
    print("  body: %s" % result["body"])
    print("Connections:")
    _table(result["connections"], ["relationship", "label", "name", "key"])
    return 0


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(
        prog="python -m triage_graph",
        description="Support triage over a Relate graph of ticket history.",
    )
    root.add_argument("--version", action="version", version="triage-graph 1.0.0")
    commands = root.add_subparsers(dest="command", required=True)

    def add_db(command):
        command.add_argument("--db", "-d", default=DEFAULT_DATABASE, help="path to the .rl store")
        command.add_argument("--json", action="store_true", help="print one JSON document")

    build = commands.add_parser("build", help="build the graph from the bundled dataset")
    build.add_argument("--dataset", help="override the dataset JSON path")
    add_db(build)
    build.set_defaults(func=build_command)

    triage = commands.add_parser("triage", help="recommend a cause and fix from free text")
    triage.add_argument("text", nargs="+", help="symptom description or ticket text")
    triage.add_argument("--limit", type=int, default=8)
    add_db(triage)
    triage.set_defaults(func=triage_command, text_join=True)

    similar = commands.add_parser("similar", help="tickets connected to a ticket")
    similar.add_argument("ticket", help="ticket key, e.g. T-1001")
    similar.add_argument("--limit", type=int, default=20)
    add_db(similar)
    similar.set_defaults(func=similar_command)

    fix = commands.add_parser("fix", help="list fixes for a cause or symptom")
    fix.add_argument("term")
    fix.add_argument("--limit", type=int, default=10)
    add_db(fix)
    fix.set_defaults(func=fix_command)

    gaps = commands.add_parser("gaps", help="unresolved tickets, uncovered symptoms, old fixes")
    add_db(gaps)
    gaps.set_defaults(func=gaps_command)

    stats = commands.add_parser("stats", help="node and relationship counts")
    add_db(stats)
    stats.set_defaults(func=stats_command)

    ticket = commands.add_parser("ticket", help="show one ticket and its connections")
    ticket.add_argument("ticket")
    add_db(ticket)
    ticket.set_defaults(func=ticket_command)
    return root


def main(argv=None) -> int:
    args = parser().parse_args(argv)
    if getattr(args, "text_join", False):
        args.text = " ".join(args.text)
    try:
        return int(args.func(args))
    except (RelateError, query.QueryError, FileNotFoundError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
