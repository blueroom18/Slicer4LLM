from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Set, Tuple, Optional

from slicer4llm.parse_ddg.parser import DDGNode, load_icdg


@dataclass
class CollapseNode:
    call_key: str
    size: int = 0
    node_ids: List[int] = field(default_factory=list)
    methods: Set[str] = field(default_factory=set)
    source_files: Set[str] = field(default_factory=set)
    source_lines: Set[int] = field(default_factory=set)
    thread_ids: Set[int] = field(default_factory=set)
    out_edges: Set[str] = field(default_factory=set)
    in_edges: Set[str] = field(default_factory=set)
    internal_edge_types: Dict[str, int] = field(default_factory=lambda: defaultdict(int))


@dataclass
class CollapseResult:
    nodes: Dict[str, CollapseNode]
    edges: Set[Tuple[str, str, str]]  # (src_call_key, dst_call_key, edge_type)
    meta: Dict[str, object]


EDGE_PRIORITY = ["data", "control", "temporal", "other"]


def key_for(node: DDGNode) -> str:
    return f"{node.method} | tid:{node.thread_id}"


def choose_edge_type(types: List[str]) -> str:
    for et in EDGE_PRIORITY:
        if et in types:
            return et
    return types[0] if types else "other"


def aggregate(nodes: Dict[int, DDGNode]) -> CollapseResult:
    # root candidates: nodes without in_edges; fall back to smallest id if none
    roots = [nid for nid, n in nodes.items() if not n.in_edges]
    if not roots and nodes:
        roots = [min(nodes.keys())]

    agg_nodes: Dict[str, CollapseNode] = {}
    edges: Set[Tuple[str, str, str]] = set()
    assignment: Dict[int, str] = {}
    queue: deque[int] = deque(roots)

    def ensure_agg(k: str) -> CollapseNode:
        if k not in agg_nodes:
            agg_nodes[k] = CollapseNode(call_key=k)
        return agg_nodes[k]

    for r in roots:
        n = nodes[r]
        k = key_for(n)
        assignment[r] = k
        cn = ensure_agg(k)
        merge_node(cn, n, r)

    visited: Set[int] = set()

    while queue:
        nid = queue.popleft()
        if nid in visited:
            continue
        visited.add(nid)
        n = nodes[nid]
        src_key = assignment[nid]
        src_agg = agg_nodes[src_key]

        for et, dst_id in n.out_edges:
            if dst_id not in nodes:
                continue
            dst_node = nodes[dst_id]
            dst_key_candidate = key_for(dst_node)

            if dst_id in assignment:
                dst_key = assignment[dst_id]
            else:
                if dst_key_candidate == src_key:
                    dst_key = src_key
                else:
                    dst_key = dst_key_candidate
                assignment[dst_id] = dst_key
                cn = ensure_agg(dst_key)
                merge_node(cn, dst_node, dst_id)
                queue.append(dst_id)

            dst_key = assignment[dst_id]
            if dst_key == src_key:
                src_agg.internal_edge_types[normalize_edge(et)] += 1
            else:
                norm_et = normalize_edge(et)
                edges.add((src_key, dst_key, norm_et))
                agg_nodes[src_key].out_edges.add(dst_key)
                agg_nodes[dst_key].in_edges.add(src_key)

    # handle any unvisited nodes (disconnected pieces)
    for nid, n in nodes.items():
        if nid in assignment:
            continue
        k = key_for(n)
        assignment[nid] = k
        cn = ensure_agg(k)
        merge_node(cn, n, nid)

    meta = {
        "root_nodes": roots,
        "agg_nodes": len(agg_nodes),
        "line_nodes": len(nodes),
    }
    return CollapseResult(nodes=agg_nodes, edges=edges, meta=meta)


def normalize_edge(et: str) -> str:
    key = et.strip().lower()
    if key in EDGE_PRIORITY:
        return key
    return "other"


def merge_node(cn: CollapseNode, n: DDGNode, nid: int) -> None:
    cn.size += 1
    cn.node_ids.append(nid)
    cn.methods.add(n.method)
    cn.source_files.add(n.source_file)
    cn.source_lines.add(n.source_line)
    cn.thread_ids.add(n.thread_id)


def build_slice_filter(slice_path: Path) -> Dict[str, Set]:
    """Parse slice helper files to obtain node ids or line filters.

    Priority: raw-slice.log (node ids), else slice-dependencies.log (line numbers), else slice.log (line numbers).
    """
    base_dir = slice_path.parent
    node_ids: Set[int] = set()
    line_filter: Set[Tuple[str, int]] = set()
    dep_edges: List[Tuple[Tuple[str, int], Tuple[str, int]]] = []  # (src, dst) from slice-dependencies

    raw_file = base_dir / "raw-slice.log"
    if raw_file.exists() and slice_path.name != "slice-dependencies.log":
        with raw_file.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) < 3:
                    continue
                # format: file:line  thread  nodeId:stmt
                node_token = parts[2]
                if ":" in node_token:
                    node_token = node_token.split(":", 1)[0]
                try:
                    node_ids.add(int(node_token))
                except ValueError:
                    pass
                file_line = parts[0]
                if ":" in file_line:
                    file_name, line_no = file_line.rsplit(":", 1)
                    try:
                        line_filter.add((file_name, int(line_no)))
                    except ValueError:
                        pass
        return {"node_ids": node_ids, "lines": line_filter, "dep_edges": dep_edges}

    dep_file = base_dir / "slice-dependencies.log"
    if dep_file.exists():
        with dep_file.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if "(" not in line or ")" not in line:
                    continue
                # pattern: (file:line) ... <---- file:line
                parts = line.split("<----")
                if len(parts) == 2:
                    dst = _parse_file_line(parts[0])
                    src = _parse_file_line(parts[1])
                    if dst:
                        line_filter.add(dst)
                    if src:
                        line_filter.add(src)
                    if src and dst:
                        dep_edges.append((src, dst))
                else:
                    segs = [seg for seg in line.split() if ":" in seg]
                    for seg in segs:
                        fl = _parse_file_line(seg)
                        if fl:
                            line_filter.add(fl)
        return {"node_ids": node_ids, "lines": line_filter, "dep_edges": dep_edges}

    slice_lines = base_dir / "slice.log"
    if slice_lines.exists():
        with slice_lines.open("r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if not line or ":" not in line:
                    continue
                file_name, line_no = line.split(":", 1)
                try:
                    line_filter.add((file_name, int(line_no)))
                except ValueError:
                    pass
        return {"node_ids": node_ids, "lines": line_filter, "dep_edges": dep_edges}

    return {}


def _parse_file_line(seg: str) -> Optional[Tuple[str, int]]:
    seg = seg.strip().strip("()")
    if ":" not in seg:
        return None
    file_name, line_no = seg.split(":", 1)
    try:
        return (file_name, int(line_no))
    except ValueError:
        return None


def filter_nodes(nodes: Dict[int, DDGNode], flt: Dict[str, Set]) -> Dict[int, DDGNode]:
    if not flt:
        return nodes
    node_ids = flt.get("node_ids", set())
    line_filter = flt.get("lines", set())
    dep_edges = flt.get("dep_edges", [])

    # If dep_edges are available, do upstream-only pruning: keep only nodes on paths ending at seed lines.
    # Seed lines are heuristically chosen as self-loop sources (src==dst); fallback to the smallest line number.
    if dep_edges:
        seeds = {src for (src, dst) in dep_edges if src == dst}
        if not seeds and line_filter:
            min_line = min(line_filter, key=lambda x: x[1])
            seeds = {min_line}
        if seeds:
            reachable = set(seeds)
            changed = True
            while changed:
                changed = False
                for src, dst in dep_edges:
                    if dst in reachable and src not in reachable:
                        reachable.add(src)
                        changed = True
            line_filter = {fl for fl in line_filter if fl in reachable}

    def keep(nid: int, n: DDGNode) -> bool:
        if nid in node_ids:
            return True
        if (n.source_file, n.source_line) in line_filter:
            return True
        return False

    kept: Dict[int, DDGNode] = {}
    for nid, n in nodes.items():
        if keep(nid, n):
            kept[nid] = DDGNode(
                nid,
                n.method,
                n.source_file,
                n.source_line,
                n.thread_id,
                n.invocation_id,
                out_edges=list(n.out_edges),
                in_edges=[],
            )

    # rebuild edges only among kept nodes
    for nid, n in kept.items():
        new_out = []
        for et, dst in nodes[nid].out_edges:
            if dst in kept:
                new_out.append((et, dst))
                kept[dst].in_edges.append((et, nid))
        kept[nid].out_edges = new_out

    # Add back dependency edges that may not exist in trace but appear in slice-dependencies.
    if dep_edges:
        line_to_ids: Dict[Tuple[str, int], List[int]] = defaultdict(list)
        for nid, n in kept.items():
            line_to_ids[(n.source_file, n.source_line)].append(nid)
        for src_fl, dst_fl in dep_edges:
            for sid in line_to_ids.get(src_fl, []):
                for did in line_to_ids.get(dst_fl, []):
                    kept[sid].out_edges.append(("other", did))
                    kept[did].in_edges.append(("other", sid))

    return kept


def to_json(result: CollapseResult) -> Dict[str, object]:
    nodes_json = []
    for k, n in result.nodes.items():
        nodes_json.append(
            {
                "call_key": k,
                "size": n.size,
                "node_ids": n.node_ids,
                "methods": sorted(n.methods),
                "source_files": sorted(n.source_files),
                "source_lines": sorted(n.source_lines),
                "thread_ids": sorted(n.thread_ids),
                "out_edges": sorted(n.out_edges),
                "in_edges": sorted(n.in_edges),
                "internal_edge_types": dict(n.internal_edge_types),
            }
        )
    edges_json = []
    for src, dst, et in sorted(result.edges):
        edges_json.append({"source": src, "target": dst, "type": et})
    return {
        "nodes": nodes_json,
        "edges": edges_json,
        "meta": result.meta,
    }


def export_pdf(result: CollapseResult, path: Path) -> None:
    try:
        import graphviz
    except ImportError as exc:
        raise SystemExit("graphviz is required for PDF export. pip install graphviz") from exc

    dot = graphviz.Digraph(format="pdf")
    dot.attr(rankdir="LR")

    # Use stable synthetic node ids to avoid Graphviz interpreting '|' or ':'
    id_map: Dict[str, str] = {}
    for idx, (k, n) in enumerate(result.nodes.items()):
        node_id = f"n{idx}"
        id_map[k] = node_id
        label = f"{k}\nsize={n.size}"
        dot.node(node_id, label=label, shape="box")

    edge_map: Dict[Tuple[str, str], List[str]] = defaultdict(list)
    for src, dst, et in result.edges:
        edge_map[(src, dst)].append(et)

    for (src, dst), ets in edge_map.items():
        et = choose_edge_type(ets)
        dot.edge(id_map.get(src, src), id_map.get(dst, dst), label=et)

    dot.render(path.with_suffix(""), cleanup=True)


def collapse(path: str) -> CollapseResult:
    base_path = Path(path)
    # Allow slice-* files as entry; use sibling trace log as source and slice files as filters.
    icdg_path = base_path
    if base_path.name.startswith("slice"):
        candidate = base_path.parent / "trace.log_icdg.log"
        if candidate.exists():
            icdg_path = candidate
    nodes, meta = load_icdg(str(icdg_path))

    slice_filter = build_slice_filter(base_path)
    if slice_filter:
        nodes = filter_nodes(nodes, slice_filter)
        meta["slice_filter"] = str(base_path)
        meta["filtered_nodes"] = len(nodes)

    result = aggregate(nodes)
    result.meta = {**meta, **result.meta}
    return result


def main(argv: List[str]) -> int:
    parser = argparse.ArgumentParser(description="Collapse Slicer4J sliced DDG into function-level graph")
    parser.add_argument("icdg_path", help="Path to icdg.json or trace.log directory")
    parser.add_argument("json_output", help="Output JSON path")
    parser.add_argument("pdf_output", help="Output PDF path")

    if len(argv) != 3:
        parser.print_help()
        return 1
    args = parser.parse_args(argv)

    result = collapse(args.icdg_path)

    out_json_path = Path(args.json_output)
    out_json_path.parent.mkdir(parents=True, exist_ok=True)
    out_json_path.write_text(json.dumps(to_json(result), indent=2), encoding="utf-8")

    pdf_path = Path(args.pdf_output)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    export_pdf(result, pdf_path)

    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
