from typing import Dict, Set

DDG = Dict[int, Dict]


def slice_line(line_no: int, ddg: DDG, line_to_nodes: Dict[int, Set[int]]) -> Set[int]:
    seeds = set(line_to_nodes.get(line_no, set()))
    result: Set[int] = set()
    stack = list(seeds)

    while stack:
        nid = stack.pop()
        if nid in result:
            continue
        result.add(nid)
        meta = ddg.get(nid, {})
        deps = meta.get("data_deps", []) + meta.get("control_deps", [])
        for p in deps:
            if p not in result:
                stack.append(p)

    return result
