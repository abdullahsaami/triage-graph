"""Shared fixtures for the triage-graph test suite."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from triage_graph.dataset import build_graph, load_dataset
from triage_graph.load import load_graph
from triage_graph.relate import RelateError, find_relate

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session", autouse=True)
def relate_available():
    try:
        find_relate()
    except RelateError as exc:
        pytest.skip("Relate CLI not available: %s" % exc, allow_module_level=True)


@pytest.fixture(scope="session")
def dataset():
    return load_dataset(ROOT / "data" / "tickets.json")


@pytest.fixture(scope="session")
def graph(dataset):
    return build_graph(dataset)


@pytest.fixture(scope="session")
def database(tmp_path_factory, graph):
    path = tmp_path_factory.mktemp("relate") / "tickets.rl"
    load_graph(graph, str(path))
    return str(path)


@pytest.fixture
def modified_dataset(dataset):
    data = copy.deepcopy(dataset)
    data["tickets"] = [ticket for ticket in data["tickets"] if ticket["key"] != "T-1001"]
    return data
