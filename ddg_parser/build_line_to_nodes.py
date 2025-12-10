from typing import Dict, Set

DDG = Dict[int, Dict]


def build_line_to_nodes(ddg: DDG) -> Dict[int, Set[int]]:
    line_map: Dict[int, Set[int]] = {}
    for node_id, meta in ddg.items():
        line_no = meta.get("source_line")
        if line_no is None:
            continue
        line_map.setdefault(line_no, set()).add(node_id)
    return line_map
