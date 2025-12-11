import re
from pathlib import Path
from typing import Dict, List, Set, Tuple, Optional

DDG = Dict[int, Dict]


def parse_icdg_log(
    log_path: Path,
    target_method: Optional[str] = None,
    target_class: Optional[str] = None,
    line_range: Optional[Tuple[int, int]] = None,
        slice_dependencies_path: Optional[Path] = None,
) -> DDG:
    """
    Parse trace.log_icdg.log into a DDG-like structure.
    Returns ddg[node_id] = {source_line, method, stmt, exec_id, data_deps, control_deps}

    Notes:
        - Prefer Slicer4J-produced dependency pairs in slice-dependencies.log; fall back to
            FLOW/CALL successors only if that file is missing.
        - control_deps is left empty because the logs do not separate them explicitly.
    """
    ddg: DDG = {}
    if not log_path.exists():
        raise FileNotFoundError(f"icdg log not found: {log_path}")

    line_min, line_max = line_range if line_range else (None, None)

    line_re = re.compile(r"^(\d+), ([^,]+), ([^,]+), (.*?):.*:LINENO:(\d+):FILE:([^:]+).*:TID:(\d+)")
    succ_re = re.compile(r"SUCC:\[([^\]]*)\]")

    raw_lines = log_path.read_text().splitlines()

    # First pass: parse nodes
    for raw in raw_lines:
        m = line_re.search(raw)
        if not m:
            continue
        node_id_s, method_sig, clazz, stmt, lineno_s, file_clazz, tid = m.groups()
        lineno = int(lineno_s)
        node_id = int(node_id_s)

        if target_class and file_clazz != target_class:
            continue
        # Keep upstream lines (including callees) even before function start, but drop
        # nodes strictly after the function end to avoid downstream callers (e.g., main).
        if line_max is not None and lineno > line_max:
            continue

        ddg[node_id] = {
            "source_line": lineno,
            "method": method_sig.strip(),
            "class": file_clazz,
            "stmt": stmt.strip(),
            "exec_id": node_id,  # fallback: node id as order proxy
            "data_deps": [],
            "control_deps": [],
        }

    line_to_nodes: Dict[int, List[int]] = {}
    for nid, meta in ddg.items():
        line_to_nodes.setdefault(meta["source_line"], []).append(nid)

    dep_edges: Set[Tuple[int, int]] = set()  # (sink_line, dep_line)

    # Prefer true dependencies from slice-dependencies.log if present
    if slice_dependencies_path and slice_dependencies_path.exists():
        dep_re = re.compile(r"\(([^:]+):(\d+)\).*<----\s*([^:]+):(\d+)")
        for raw in slice_dependencies_path.read_text().splitlines():
            m = dep_re.search(raw)
            if not m:
                continue
            dep_class, dep_line_s, sink_class, sink_line_s = m.groups()
            dep_line, sink_line = int(dep_line_s), int(sink_line_s)
            if target_class and dep_class != target_class:
                continue
            if target_class and sink_class != target_class:
                continue
            if line_max is not None and (dep_line > line_max or sink_line > line_max):
                continue
            # Interpret "A <---- B" as: sink B depends on predecessor A
            if sink_line != dep_line:
                dep_edges.add((sink_line, dep_line))
    else:
        # Fallback: control-flow successors (kept for compatibility, but not ideal)
        for raw in raw_lines:
            m = line_re.search(raw)
            if not m:
                continue
            src_id_s, method_sig, clazz, stmt, lineno_s, file_clazz, tid = m.groups()
            src_id = int(src_id_s)
            if src_id not in ddg:
                continue
            succ_match = succ_re.search(raw)
            if not succ_match:
                continue
            succ_field = succ_match.group(1).strip()
            if not succ_field:
                continue
            for entry in succ_field.split(","):
                entry = entry.strip()
                sm = re.match(r"(\d+) \(([\w_]+)\)", entry)
                if not sm:
                    continue
                dst_s, edge_type = sm.groups()
                dst = int(dst_s)
                if dst not in ddg:
                    continue
                if ddg[dst]["source_line"] != ddg[src_id]["source_line"]:
                    dep_edges.add((ddg[dst]["source_line"], ddg[src_id]["source_line"]))

    # Attach edges at node level (backward: target depends on source)
    for t_line, s_line in dep_edges:
        for tid in line_to_nodes.get(t_line, []):
            for sid in line_to_nodes.get(s_line, []):
                if sid not in ddg[tid]["data_deps"]:
                    ddg[tid]["data_deps"].append(sid)

    return ddg
