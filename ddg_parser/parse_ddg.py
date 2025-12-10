import re
from pathlib import Path
from typing import Dict, List, Set, Tuple, Optional

DDG = Dict[int, Dict]


def parse_icdg_log(
    log_path: Path,
    target_method: Optional[str] = None,
    target_class: Optional[str] = None,
    line_range: Optional[Tuple[int, int]] = None,
) -> DDG:
    """
    Parse trace.log_icdg.log into a DDG-like structure.
    Returns ddg[node_id] = {source_line, method, stmt, exec_id, data_deps, control_deps}

    Notes:
    - Slicer4J's icdg log encodes successors with edge labels (FLOW_EDGE, CALL_EDGE, etc.).
      We treat all as data dependencies for backward slicing.
    - control_deps is left empty because the log does not separate them explicitly.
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
        if target_method and target_method not in method_sig:
            continue
        if line_min is not None and lineno < line_min:
            continue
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

    # Second pass: parse edges, keep only if both ends kept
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
            # Treat every edge as data dependency; control_deps left empty
            ddg[src_id]["data_deps"].append(dst)

    return ddg
