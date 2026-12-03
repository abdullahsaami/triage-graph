"""Query semantics asserted against the committed-style graph."""

from __future__ import annotations

import pytest

from triage_graph import query


def test_triage_login_loop(database):
    result = query.triage(database, "login loop on Atlas Cloud")
    assert result["matched_symptoms"][0]["name"] == "login loop"
    assert result["causes"][0]["name"] == "expired session cookie"
    fix = result["recommendation"]["fix"]
    assert fix["key"] == "fix:F-001"
    assert fix["verified"] is True
    assert result["recommendation"]["doc"]["key"] == "doc:D-014"
    assert result["recommendation"]["team"] == "Auth Team"


def test_triage_prefers_current_fix(database):
    result = query.fixes_for(database, "expired session cookie")
    first = result["fixes"][0]
    assert first["key"] == "fix:F-001"
    second = next(row for row in result["fixes"] if row["key"] == "fix:F-002")
    assert second["verified"] is False
    assert second["superseded_by"] == "fix:F-001"


def test_triage_webhook_retries(database):
    result = query.triage(database, "webhook retries")
    names = {cause["name"] for cause in result["causes"]}
    assert "webhook signature mismatch" in names
    assert result["recommendation"]["fix"]["title"] == "Reload webhook signing secret"


def test_unknown_text_is_handled(database):
    result = query.triage(database, "completely unknown banana problems")
    assert result["causes"] == []
    assert result["recommendation"] is None
    assert "No known symptom" in result["message"]


def test_similar_tickets(database):
    result = query.similar(database, "T-1001", limit=5)
    keys = {row["key"] for row in result["similar"]}
    assert "T-1002" in keys
    assert "T-1001" not in keys
    assert all(int(row["shared"]) >= 1 for row in result["similar"])


def test_gaps(database):
    result = query.gaps(database)
    assert result["counts"]["unresolved_tickets"] >= 3
    assert any(row["key"] == "symptom:2fa-challenge-fails" for row in result["symptoms_without_verified_fix"])
    assert result["superseded_fixes"][0]["old"] == "fix:F-002"


def test_ticket_details(database):
    result = query.ticket(database, "T-1001")
    assert result["status"] == "resolved"
    relationships = {row["relationship"] for row in result["connections"]}
    assert {"REPORTS", "DIAGNOSED_AS", "RESOLVED_BY", "ABOUT"} <= relationships


def test_missing_ticket(database):
    with pytest.raises(query.NotFound):
        query.ticket(database, "T-99999")


def test_stats_and_export(database):
    stats = query.stats(database)
    assert stats["nodes"]["Ticket"] == 68
    assert stats["edges"]["REPORTS"] == 68
    exported = query.all_graph_data(database)
    assert len(exported["nodes"]) >= 100
    assert any(edge["type"] == "INDICATES" for edge in exported["edges"])
