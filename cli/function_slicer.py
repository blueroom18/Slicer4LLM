#!/usr/bin/env python3
"""Function-level dynamic slicing CLI (single Slicer4J run)."""
import argparse
import json
import sys
from pathlib import Path
from typing import Optional

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ddg_parser.parse_ddg import parse_icdg_log
from ddg_parser.build_line_to_nodes import build_line_to_nodes
from slicing.slice_function import slice_function
from graph.build_function_graph import build_dot, render_dot
from slicer_runner.full_run_slicer4j import run_slicer4j_once


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Function-level dynamic slicing (single Slicer4J run)")
    p.add_argument("--source-file", required=True, help="Path to Java source")
    p.add_argument("--class-name", required=True, help="Class name (for filtering icdg)")
    p.add_argument("--method-name", required=True, help="Method name substring to keep (e.g., f4)")
    p.add_argument("--start-line", type=int, required=True, help="Function start line")
    p.add_argument("--end-line", type=int, required=True, help="Function end line")
    p.add_argument("--jar", required=True, help="Path to target jar")
    p.add_argument("--out-dir", required=True, help="Output directory")
    p.add_argument("--slicer-script", default=str(Path(__file__).resolve().parents[1] / "Slicer4J" / "scripts" / "slicer4j.py"),
                   help="Path to slicer4j.py")
    p.add_argument("--backward-line", help="Backward criterion (default: class:end_line)")
    p.add_argument("--main-class-args", help="Main class args for slicer4j.py")
    p.add_argument("--test-class", help="JUnit test class")
    p.add_argument("--test-method", help="JUnit test method")
    p.add_argument("--dependencies", help="Dependencies folder for slicer4j")
    p.add_argument("--framework-models", help="Framework models path")
    p.add_argument("--no-run", action="store_true", help="Reuse existing icdg log; do not rerun slicer4j")
    p.add_argument("--debug", action="store_true", help="Pass -debug to slicer4j")
    return p.parse_args()


def main():
    args = parse_args()

    source_file = Path(args.source_file).resolve()
    out_dir = Path(args.out_dir).resolve()
    slicer_script = Path(args.slicer_script).resolve()
    jar_path = Path(args.jar).resolve()

    out_dir.mkdir(parents=True, exist_ok=True)

    backward = args.backward_line or f"{args.class_name}:{args.end_line}"

    if not args.no_run:
        run_slicer4j_once(
            slicer_script=slicer_script,
            jar=jar_path,
            out_dir=out_dir,
            backward_line=backward,
            main_class_args=args.main_class_args,
            test_class=args.test_class,
            test_method=args.test_method,
            dependencies=args.dependencies,
            framework_models=args.framework_models,
            debug=args.debug,
        )

    icdg_log = out_dir / "trace.log_icdg.log"
    slice_deps = out_dir / "slice-dependencies.log"
    ddg = parse_icdg_log(
        icdg_log,
        target_method=args.method_name,
        target_class=args.class_name,
        line_range=(args.start_line, args.end_line),
        slice_dependencies_path=slice_deps,
    )
    line_to_nodes = build_line_to_nodes(ddg)

    fn_lines = list(range(args.start_line, args.end_line + 1))
    slices = slice_function(fn_lines, ddg, line_to_nodes)

    summary = {
        "function": args.method_name,
        "class": args.class_name,
        "source_file": str(source_file),
        "jar": str(jar_path),
        "line_range": [args.start_line, args.end_line],
        "slices": slices,
    }
    summary_path = out_dir / "function_slices.json"
    summary_path.write_text(json.dumps(summary, indent=2))
    print(f"[summary] wrote {summary_path}")

    dot_str = build_dot(args.method_name, slices, ddg, line_to_nodes)
    dot_path = out_dir / "function_slice.dot"
    render_dot(dot_str, dot_path)
    print(f"[graph] wrote {dot_path}")


if __name__ == "__main__":
    main()
