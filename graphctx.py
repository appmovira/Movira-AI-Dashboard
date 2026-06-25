"""Índice navegable del grafo entrante (nodos, aristas, valores)."""
from __future__ import annotations
from collections import defaultdict
from typing import Optional
from models import InsightRequest, GraphNode, NodeValue


class GraphContext:
    def __init__(self, req: InsightRequest):
        self.req = req
        self.nodes: dict[str, GraphNode] = {n.id: n for n in req.grafo}
        self.values: dict[str, NodeValue] = {v.node_id: v for v in req.valores}
        self.out_edges = defaultdict(list)   # source_id -> [edge]
        self.in_edges = defaultdict(list)    # target_id -> [edge]
        for e in req.aristas:
            self.out_edges[e.source].append(e)
            self.in_edges[e.target].append(e)

    def node(self, node_id: str) -> Optional[GraphNode]:
        return self.nodes.get(node_id)

    def value(self, node_id: str) -> Optional[NodeValue]:
        return self.values.get(node_id)

    def label(self, node_id: str) -> str:
        n = self.nodes.get(node_id)
        if not n:
            return node_id
        return n.label or n.module or n.type

    def upstream_module(self, node_id: str, max_depth: int = 8) -> Optional[str]:
        """Sube por las aristas hasta encontrar el módulo de un nodo fuente."""
        seen: set[str] = set()
        stack = [(node_id, 0)]
        while stack:
            nid, depth = stack.pop()
            if nid in seen or depth > max_depth:
                continue
            seen.add(nid)
            n = self.nodes.get(nid)
            if n and n.family.value == "source" and n.module:
                return n.module
            for e in self.in_edges.get(nid, []):
                stack.append((e.source, depth + 1))
        return None

    def downstream_output(self, node_id: str, max_depth: int = 8) -> Optional[GraphNode]:
        """Baja por las aristas hasta encontrar el primer nodo de salida (KPI)."""
        seen: set[str] = set()
        stack = [(node_id, 0)]
        while stack:
            nid, depth = stack.pop()
            if nid in seen or depth > max_depth:
                continue
            seen.add(nid)
            n = self.nodes.get(nid)
            if n and n.family.value == "output" and nid != node_id:
                return n
            for e in self.out_edges.get(nid, []):
                stack.append((e.target, depth + 1))
        return None

    def ordered_inputs(self, node_id: str):
        """Aristas entrantes en el orden recibido (= orden input1, input2, … del dashboard)."""
        return list(self.in_edges.get(node_id, []))

    def transform_nodes(self) -> list[GraphNode]:
        return [
            n for n in self.req.grafo
            if n.family.value == "transform" and ("expression" in n.config or n.type == "formula")
        ]

    def present_modules(self) -> list[str]:
        mods = {n.module for n in self.req.grafo if n.family.value == "source" and n.module}
        return sorted(mods)
