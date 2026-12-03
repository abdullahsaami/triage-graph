"""Loading into Relate is real, idempotent, and cleans up stale symbols."""

from __future__ import annotations

from triage_graph.dataset import build_graph
from triage_graph.load import load_graph
from triage_graph.relate import run_query


def test_build_counts_match_database(database, graph):
    expected = graph.counts()
    summary = load_graph(graph, database)
    for key, value in expected.items():
        if key.startswith("edge:"):
            assert summary["database_edges"][key[5:]] == value
        else:
            assert summary["database_nodes"][key] == value


def test_rebuild_is_idempotent(database, graph):
    first = load_graph(graph, database)
    second = load_graph(graph, database)
    assert first["database_nodes"] == second["database_nodes"]
    assert first["database_edges"] == second["database_edges"]
    assert first["build_id"] != second["build_id"]
    rows = run_query(
        database,
        "MATCH (t:Ticket) RETURN count(*) AS n",
    )
    assert int(rows[0]["n"]) == 68


def test_stale_ticket_is_removed(tmp_path, graph, modified_dataset):
    isolated = str(tmp_path / "stale.rl")
    load_graph(graph, isolated)
    load_graph(build_graph(modified_dataset), isolated)
    rows = run_query(
        isolated,
        "MATCH (t:Ticket {key: $payload.key}) RETURN count(*) AS n",
        payload={"key": "T-1001"},
    )
    assert int(rows[0]["n"]) == 0
    rows = run_query(isolated, "MATCH (t:Ticket) RETURN count(*) AS n")
    assert int(rows[0]["n"]) == 67


def test_constraints_exist(database):
    rows = run_query(database, "SHOW CONSTRAINTS", read_only=True)
    names = {str(row.get("name", "")) for row in rows}
    assert "triage_ticket_key" in names
