"""Turn the synthetic support JSON into a graph of nodes and edges.

The transformation is deterministic and deliberately conservative: an
inferred link is written only when the dataset supports it.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict

from .model import Edge, Graph, Node

DEFAULT_DATASET = Path(__file__).resolve().parent.parent / "data" / "tickets.json"

EDGE_SPECS = (
    ("ABOUT", "Ticket", "Product"),
    ("IN_COMPONENT", "Ticket", "Component"),
    ("REPORTS", "Ticket", "Symptom"),
    ("DIAGNOSED_AS", "Ticket", "Cause"),
    ("RESOLVED_BY", "Ticket", "Fix"),
    ("ROUTED_TO", "Ticket", "Team"),
    ("DUPLICATE_OF", "Ticket", "Ticket"),
    ("DOCUMENTED_IN", "Fix", "Doc"),
    ("FIXES", "Fix", "Cause"),
    ("SUPERSEDES", "Fix", "Fix"),
    ("INDICATES", "Symptom", "Cause"),
    ("HANDLED_BY", "Cause", "Team"),
)


def load_dataset(path: str | Path = DEFAULT_DATASET) -> Dict[str, object]:
    source = Path(path).expanduser()
    if not source.exists():
        raise FileNotFoundError("dataset not found: %s" % source)
    return json.loads(source.read_text(encoding="utf-8"))


def build_graph(data: Dict[str, object]) -> Graph:
    repo = str(data.get("repo", "support-history"))
    graph = Graph(repo=repo)

    for label in ("products", "components", "symptoms", "causes", "fixes", "docs", "teams", "tickets"):
        for raw in data.get(label, []):  # type: ignore[union-attr]
            item = dict(raw)  # type: ignore[arg-type]
            key = item.pop("key")
            props = {k: v for k, v in item.items() if not isinstance(v, list)}
            props["key"] = key
            singular = {
                "products": "Product", "components": "Component",
                "symptoms": "Symptom", "causes": "Cause", "fixes": "Fix",
                "docs": "Doc", "teams": "Team", "tickets": "Ticket",
            }[label]
            graph.nodes.append(Node(label=singular, key=key, props=props))

    def add(edge_type: str, src_label: str, src: str, dst_label: str, dst: str, **props: object) -> None:
        if src and dst:
            graph.edges.append(
                Edge(edge_type, src, dst, src_label, dst_label, dict(props))
            )

    # Inferred links. A symptom is linked to a cause only when at least two
    # tickets agree; a cause to a team when at least two resolved tickets agree.
    symptom_cause: Counter[tuple[str, str]] = Counter()
    cause_team: Counter[tuple[str, str]] = Counter()

    for raw in data.get("tickets", []):  # type: ignore[union-attr]
        ticket = raw  # type: ignore[assignment]
        key = str(ticket["key"])
        add("ABOUT", "Ticket", key, "Product", str(ticket.get("product", "")))
        add("IN_COMPONENT", "Ticket", key, "Component", str(ticket.get("component", "")))
        add("ROUTED_TO", "Ticket", key, "Team", str(ticket.get("team", "")))
        for symptom in ticket.get("symptoms", []):
            add("REPORTS", "Ticket", key, "Symptom", str(symptom))
        for cause in ticket.get("causes", []):
            add("DIAGNOSED_AS", "Ticket", key, "Cause", str(cause))
            if ticket.get("status") == "resolved" and ticket.get("team"):
                cause_team[(str(cause), str(ticket["team"]))] += 1
        for fix in ticket.get("fixes", []):
            add("RESOLVED_BY", "Ticket", key, "Fix", str(fix))
        if ticket.get("duplicate_of"):
            add("DUPLICATE_OF", "Ticket", key, "Ticket", str(ticket["duplicate_of"]))
        if ticket.get("status") in ("resolved", "duplicate"):
            for symptom in ticket.get("symptoms", []):
                for cause in ticket.get("causes", []):
                    symptom_cause[(str(symptom), str(cause))] += 1

    for raw in data.get("fixes", []):  # type: ignore[union-attr]
        fix = raw  # type: ignore[assignment]
        key = str(fix["key"])
        if fix.get("doc"):
            add("DOCUMENTED_IN", "Fix", key, "Doc", str(fix["doc"]))
        for cause in fix.get("causes", []):
            add("FIXES", "Fix", key, "Cause", str(cause))
        for older in fix.get("supersedes", []):
            add("SUPERSEDES", "Fix", key, "Fix", str(older), effective=str(fix.get("effective", "")))

    for (symptom, cause), count in sorted(symptom_cause.items()):
        if count >= 2:
            add("INDICATES", "Symptom", symptom, "Cause", cause, tickets=count)
    for (cause, team), count in sorted(cause_team.items()):
        if count >= 2:
            add("HANDLED_BY", "Cause", cause, "Team", team, tickets=count)

    return graph


def build_default_graph() -> Graph:
    return build_graph(load_dataset())


def edge_counts(graph: Graph) -> Dict[str, int]:
    counts: Dict[str, int] = defaultdict(int)
    for edge in graph.edges:
        counts[edge.type] += 1
    return dict(counts)
