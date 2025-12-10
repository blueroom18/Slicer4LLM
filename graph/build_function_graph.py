import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Set

DDG = Dict[int, Dict]


def build_dot(function_name: str, slices: List[Dict], ddg: DDG, line_to_nodes: Dict[int, Set[int]]) -> str:
    lines = ["digraph function_slice {", "  rankdir=LR;", f"  root [label=\"{function_name}\", shape=box, style=filled, fillcolor=lightgray];"]
    for idx, sl in enumerate(slices):
        line_no = sl.get("line")
        node_ids = set(sl.get("nodes", []))
        cluster = f"cluster_{idx}"
        lines.append(f"  subgraph {cluster} {{")
        lines.append(f"    label=\"slice line {line_no}\";")
        # seeds = intersection of slice nodes and line_to_nodes[line]
        seeds = node_ids.intersection(line_to_nodes.get(line_no, set()))
        if not node_ids:
            synth = f"s{idx}_seed"
            lines.append(f"    {synth} [label=\"line {line_no} (no nodes)\", shape=box, style=dashed];")
            lines.append("  }")
            lines.append(f"  root -> {synth} [label=\"slice_{idx}\"]; ")
            continue

        # nodes
        for nid in sorted(node_ids):
            meta = ddg.get(nid, {})
            stmt = meta.get("stmt", "").replace("\"", "'")
            lineno = meta.get("source_line", "")
            node_name = f"s{idx}_{nid}"
            lines.append(f"    {node_name} [label=\"{stmt}\\nline {lineno}\", shape=ellipse];")
        # edges inside slice (only between kept nodes)
        for nid in sorted(node_ids):
            meta = ddg.get(nid, {})
            for dep in meta.get("data_deps", []) + meta.get("control_deps", []):
                if dep in node_ids:
                    lines.append(f"    s{idx}_{nid} -> s{idx}_{dep};")
        lines.append("  }")

        if not seeds:
            seeds = node_ids
        seed_names = [f"s{idx}_{nid}" for nid in sorted(seeds)]
        for sn in seed_names:
            lines.append(f"  root -> {sn} [label=\"slice_{idx}\"]; ")
    lines.append("}")
    return "\n".join(lines)


def render_dot(dot_str: str, out_path: Path) -> None:
    out_path.write_text(dot_str)
    dot_bin = shutil.which("dot")
    if not dot_bin:
        print("[warn] graphviz dot not found; skipping PDF render")
        return
    pdf_path = out_path.with_suffix(".pdf")
    result = subprocess.run([dot_bin, "-Tpdf", str(out_path), "-o", str(pdf_path)], capture_output=True, text=True)
    if result.returncode != 0:
        print(f"[warn] dot failed: {result.stderr.strip()}")
    else:
        print(f"[graph] wrote {pdf_path}")
