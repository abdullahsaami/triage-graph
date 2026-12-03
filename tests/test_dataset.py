"""The bundled dataset is deterministic, self-consistent, and fictional."""

from __future__ import annotations

from collections import Counter


def test_dataset_counts(dataset):
    assert len(dataset["tickets"]) == 68
    assert len(dataset["symptoms"]) == 12
    assert len(dataset["causes"]) == 11
    assert len(dataset["fixes"]) == 12
    assert len(dataset["docs"]) == 11
    assert len(dataset["teams"]) == 4


def test_ticket_keys_are_unique(dataset):
    keys = [ticket["key"] for ticket in dataset["tickets"]]
    assert len(keys) == len(set(keys))
    assert keys[0] == "T-1001"


def test_all_references_exist(dataset):
    products = {item["key"] for item in dataset["products"]}
    components = {item["key"] for item in dataset["components"]}
    symptoms = {item["key"] for item in dataset["symptoms"]}
    causes = {item["key"] for item in dataset["causes"]}
    fixes = {item["key"] for item in dataset["fixes"]}
    docs = {item["key"] for item in dataset["docs"]}
    teams = {item["key"] for item in dataset["teams"]}
    tickets = {ticket["key"] for ticket in dataset["tickets"]}
    for ticket in dataset["tickets"]:
        assert ticket["product"] in products
        assert ticket["component"] in components
        assert ticket["team"] in teams
        assert set(ticket["symptoms"]) <= symptoms
        assert set(ticket["causes"]) <= causes
        assert set(ticket["fixes"]) <= fixes
        if ticket["duplicate_of"]:
            assert ticket["duplicate_of"] in tickets
    for fix in dataset["fixes"]:
        assert fix["doc"] in docs
        assert set(fix["causes"]) <= causes
        assert set(fix["supersedes"]) <= fixes


def test_dataset_contains_realistic_edge_cases(dataset):
    statuses = Counter(ticket["status"] for ticket in dataset["tickets"])
    assert statuses["resolved"] > 50
    assert statuses["duplicate"] >= 6
    assert statuses["investigating"] >= 3
    assert any(fix["supersedes"] for fix in dataset["fixes"])
    assert any(not fix["verified"] for fix in dataset["fixes"])


def test_no_personal_data_fields(dataset):
    forbidden = {"email", "phone", "customer_name", "user_id", "address"}
    for ticket in dataset["tickets"]:
        assert not forbidden.intersection(ticket)
