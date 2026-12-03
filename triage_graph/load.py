"""Load the support graph into a single Relate .rl store.

Stable keys and a per-build id make a rebuild idempotent: nodes are MERGEd on
key, old edges are removed, and nodes that disappeared from the dataset are
deleted after the new graph is in place.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from pathlib import Path
from typing import Dict, List, Optional

from .model import Edge, Graph, Node
from .relate import run_query, run_script

DEFAULT_DATABASE = "graph/support.rl"

NODE_LABELS = ("Product", "Component", "Symptom", "Cause", "Fix", "Doc", "Team", "Ticket")


def _constraints() -> List[str]:
    statements = []
    for label in NODE_LABELS:
        statements.append(
            "CREATE CONSTRAINT triage_%s_key IF NOT EXISTS "
            "FOR (n:%s) REQUIRE n.key IS UNIQUE" % (label.lower(), label)
        )
    statements.append(
        "CREATE INDEX triage_ticket_status IF NOT EXISTS FOR (n:Ticket) ON (n.status)"
    )
    statements.append(
        "CREATE INDEX triage_symptom_name IF NOT EXISTS FOR (n:Symptom) ON (n.name)"
    )
    return statements


def _node_groups(nodes: List[Node], repo: str, build_id: str) -> Dict[str, List[Dict[str, object]]]:
    grouped: Dict[str, List[Dict[str, object]]] = defaultdict(list)
    for node in nodes:
        props = dict(node.props)
        props["repo"] = repo
        props["build_id"] = build_id
        grouped[node.label].append(props)
    return dict(grouped)


def _edge_groups(edges: List[Edge], repo: str, build_id: str):
    grouped: Dict[tuple[str, str, str], List[Dict[str, object]]] = defaultdict(list)
    for edge in edges:
        props = dict(edge.props)
        props["repo"] = repo
        props["build_id"] = build_id
        grouped[(edge.type, edge.src_label, edge.dst_label)].append(
            {"src": edge.src, "dst": edge.dst, "props": props}
        )
    specs = []
    payload_edges: Dict[str, List[Dict[str, object]]] = {}
    for index, (spec, rows) in enumerate(sorted(grouped.items())):
        name = "edges_%d" % index
        edge_type, src_label, dst_label = spec
        specs.append({
            "name": name,
            "type": edge_type,
            "src_label": src_label,
            "dst_label": dst_label,
        })
        payload_edges[name] = rows
    return specs, payload_edges


def load_graph(
    graph: Graph,
    database: str = DEFAULT_DATABASE,
    build_id: Optional[str] = None,
) -> Dict[str, object]:
    """Write the graph and return a summary with database counts."""
    repo = graph.repo
    build_id = build_id or uuid.uuid4().hex
    specs, payload_edges = _edge_groups(graph.edges, repo, build_id)
    payload: Dict[str, object] = {
        "repo": repo,
        "build_id": build_id,
        "nodes": _node_groups(graph.nodes, repo, build_id),
        "edges": payload_edges,
        "specs": specs,
    }

    db_path = Path(database).expanduser()
    if db_path.parent and not db_path.parent.exists():
        db_path.parent.mkdir(parents=True, exist_ok=True)

    statements = list(_constraints())
    statements.append(
        "MATCH ()-[r]->() "
        "WHERE r.repo = $payload.repo AND r.build_id <> $payload.build_id "
        "DELETE r"
    )
    for label in NODE_LABELS:
        statements.append(
            "UNWIND $payload.nodes.%s AS n "
            "MERGE (x:%s {key: n.key}) SET x = n" % (label, label)
        )
    for spec in specs:
        statement = (
            "UNWIND $payload.edges.{name} AS e\n"
            "MATCH (a:{src_label} {{key: e.src}})\n"
            "MATCH (b:{dst_label} {{key: e.dst}})\n"
            "MERGE (a)-[r:{type}]->(b)\n"
            "SET r = e.props"
        ).format(**spec)
        statements.append(statement)
    statements.append(
        "MATCH (n) "
        "WHERE n.repo = $payload.repo AND n.build_id <> $payload.build_id "
        "DETACH DELETE n"
    )

    run_script(str(db_path), statements, payload=payload, timeout=600)

    node_counts = run_query(
        str(db_path),
        "MATCH (n) WHERE n.repo = $payload.repo "
        "RETURN labels(n)[0] AS label, count(*) AS count ORDER BY label",
        payload={"repo": repo},
    )
    edge_counts = run_query(
        str(db_path),
        "MATCH ()-[r]->() WHERE r.repo = $payload.repo "
        "RETURN type(r) AS type, count(*) AS count ORDER BY type",
        payload={"repo": repo},
    )

    summary = graph.counts()
    summary.update({
        "database": str(db_path),
        "repo": repo,
        "build_id": build_id,
        "database_nodes": {
            str(row["label"]): int(row["count"]) for row in node_counts
        },
        "database_edges": {
            str(row["type"]): int(row["count"]) for row in edge_counts
        },
    })
    return summary
