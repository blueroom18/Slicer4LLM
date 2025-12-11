from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class DDGNode:
    node_id: int
    method: str
    source_file: str
    source_line: int
    thread_id: int
    invocation_id: Optional[int]
    out_edges: List[Tuple[str, int]] = field(default_factory=list)
    in_edges: List[Tuple[str, int]] = field(default_factory=list)

    def add_out(self, edge_type: str, target: int) -> None:
        self.out_edges.append((edge_type, target))

    def add_in(self, edge_type: str, source: int) -> None:
        self.in_edges.append((edge_type, source))


EDGE_NORM = {
    "call_edge": "control",
    "flow_edge": "temporal",
    "data_edge": "data",
}


def _norm(edge_type: str) -> str:
    key = edge_type.strip().lower()
    return EDGE_NORM.get(key, key)


def prefer_icdg_file(path: Path) -> Path:
    if path.is_dir():
        for name in ("icdg.json", "icdg.log", "trace.log_icdg.log", "trace.log"):
            cand = path / name
            if cand.exists():
                return cand
    return path


def load_icdg(path: str) -> Tuple[Dict[int, DDGNode], Dict[str, object]]:
    p = prefer_icdg_file(Path(path))
    if not p.exists():
        raise FileNotFoundError(f"Slicer4J output not found: {p}")

    if p.suffix.lower() == ".json":
        nodes = _parse_json(p)
    else:
        nodes = _parse_log(p)

    build_in_edges(nodes)
    completed = ensure_invocation_ids(nodes)
    meta = {"source_path": str(p), "invocation_completed": completed}
    return nodes, meta


def _parse_json(path: Path) -> Dict[int, DDGNode]:
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    raw_nodes = payload.get("nodes") or payload.get("ddg_nodes") or payload
    nodes: Dict[int, DDGNode] = {}
    for item in raw_nodes:
        node_id = int(item["node_id"])
        method = str(item.get("method", ""))
        source_file = str(item.get("source_file") or item.get("file") or "")
        source_line = int(item.get("source_line", -1))
        thread_id = int(item.get("thread_id", 0))
        invocation_id = item.get("invocation_id")
        if invocation_id is not None:
            try:
                invocation_id = int(invocation_id)
            except ValueError:
                invocation_id = None
        node = DDGNode(node_id, method, source_file, source_line, thread_id, invocation_id)
        for dep in item.get("edges") or item.get("deps") or []:
            edge_type = _norm(str(dep.get("type", "")))
            target = dep.get("to") or dep.get("target")
            if target is None:
                continue
            try:
                tid = int(target)
            except ValueError:
                continue
            node.add_out(edge_type, tid)
        nodes[node_id] = node
    return nodes


def _parse_log(path: Path) -> Dict[int, DDGNode]:
    nodes: Dict[int, DDGNode] = {}
    lineno_re = re.compile(r"LINENO:(-?\d+)")
    file_re = re.compile(r"FILE:([^:]+)")
    thread_re = re.compile(r"TID:(-?\d+)")
    succ_re = re.compile(r"SUCC:\[(.*?)\]")

    with path.open("r", encoding="utf-8", errors="ignore") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                header, _ = line.split(":THREAD:", 1)
            except ValueError:
                header = line
            parts = [p.strip() for p in header.split(",")]
            if len(parts) < 3:
                continue
            try:
                node_id = int(parts[0])
            except ValueError:
                continue
            method_sig = parts[1]
            clazz = parts[2]
            method = f"{clazz}.{method_sig}"
            lineno_match = lineno_re.search(line)
            source_line = int(lineno_match.group(1)) if lineno_match else -1
            file_match = file_re.search(line)
            source_file = file_match.group(1) if file_match else ""
            thread_match = thread_re.search(line)
            thread_id = int(thread_match.group(1)) if thread_match else 0

            node = DDGNode(node_id, method, source_file, source_line, thread_id, None)

            succ_match = succ_re.search(line)
            succ_raw = succ_match.group(1) if succ_match else ""
            if succ_raw:
                tokens = [tok.strip() for tok in re.split(r"[;,]", succ_raw) if tok.strip()]
                for tok in tokens:
                    m = re.match(r"(\d+)\s*\(([^)]+)\)", tok)
                    if not m:
                        continue
                    target_id = int(m.group(1))
                    edge_type = _norm(m.group(2))
                    node.add_out(edge_type, target_id)
            nodes[node_id] = node
    return nodes


def build_in_edges(nodes: Dict[int, DDGNode]) -> None:
    for node in nodes.values():
        node.in_edges.clear()
    for src_id, src in nodes.items():
        for et, dst_id in src.out_edges:
            dst = nodes.get(dst_id)
            if dst:
                dst.add_in(et, src_id)


def ensure_invocation_ids(nodes: Dict[int, DDGNode]) -> bool:
    completed = True
    counters: Dict[tuple, int] = {}
    for nid in sorted(nodes.keys()):
        n = nodes[nid]
        if n.invocation_id is None:
            completed = False
            key = (n.method, n.thread_id)
            counters.setdefault(key, 0)
            n.invocation_id = counters[key]
            counters[key] += 1
    return completed
