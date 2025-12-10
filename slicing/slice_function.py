from typing import Dict, List, Set, Tuple

from .slice_line import slice_line

DDG = Dict[int, Dict]


def slice_function(fn_lines: List[int], ddg: DDG, line_to_nodes: Dict[int, Set[int]]):
    seen: Set[int] = set()
    slices: List[Dict] = []
    for line_no in reversed(fn_lines):
        s = slice_line(line_no, ddg, line_to_nodes)
        if not s:
            # even if empty, record for transparency
            slices.append({"line": line_no, "nodes": []})
            continue
        if s.issubset(seen):
            continue
        slices.append({"line": line_no, "nodes": sorted(s)})
        seen |= s
    slices.reverse()
    return slices
