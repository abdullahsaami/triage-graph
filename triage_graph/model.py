"""Graph model shared by the dataset builder, loader, and query layer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List


@dataclass
class Node:
    label: str
    key: str
    props: Dict[str, Any]


@dataclass
class Edge:
    type: str
    src: str
    dst: str
    src_label: str
    dst_label: str
    props: Dict[str, Any] = field(default_factory=dict)


@dataclass
class Graph:
    repo: str
    nodes: List[Node] = field(default_factory=list)
    edges: List[Edge] = field(default_factory=list)

    def counts(self) -> Dict[str, int]:
        result: Dict[str, int] = {}
        for node in self.nodes:
            result[node.label] = result.get(node.label, 0) + 1
        for edge in self.edges:
            key = "edge:%s" % edge.type
            result[key] = result.get(key, 0) + 1
        return result
