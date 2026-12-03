"""The dataset-to-graph transformation is deterministic and conservative."""

from __future__ import annotations

from collections import Counter

from triage_graph.dataset import build_graph
from triage_graph.model import Graph


def test_graph_shape(graph):
    assert isinstance(graph, Graph)
    counts = graph.counts()
    assert counts["Ticket"] == 68
    assert counts["Symptom"] == 12
    assert counts["Cause"] == 11
    assert counts["Fix"] == 12
    assert counts["Doc"] == 11
    assert counts["edge:REPORTS"] == 68
    assert counts["edge:RESOLVED_BY"] == 52
    assert counts["edge:DOCUMENTED_IN"] == 12
    assert counts["edge:SUPERSEDES"] == 1


def test_inferred_links_need_two_tickets(graph):
    indicates = [edge for edge in graph.edges if edge.type == "INDICATES"]
    assert indicates
    assert all(int(edge.props["tickets"]) >= 2 for edge in indicates)
    keys = {(edge.src, edge.dst) for edge in indicates}
    assert ("symptom:login-loop", "cause:expired-session-cookie") in keys
    assert ("symptom:2fa-challenge-fails", "cause:expired-session-cookie") not in keys


def test_stale_fix_is_superseded(graph):
    edges = [edge for edge in graph.edges if edge.type == "SUPERSEDES"]
    assert len(edges) == 1
    assert edges[0].src == "fix:F-001"
    assert edges[0].dst == "fix:F-002"


def test_build_is_deterministic(dataset):
    first = build_graph(dataset)
    second = build_graph(dataset)
    assert first.counts() == second.counts()
    assert [(edge.type, edge.src, edge.dst) for edge in first.edges] == [
        (edge.type, edge.src, edge.dst) for edge in second.edges
    ]
