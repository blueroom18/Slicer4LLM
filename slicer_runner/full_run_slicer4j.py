import subprocess
from pathlib import Path
from typing import Optional


def run_slicer4j_once(
    slicer_script: Path,
    jar: Path,
    out_dir: Path,
    backward_line: str,
    main_class_args: Optional[str] = None,
    test_class: Optional[str] = None,
    test_method: Optional[str] = None,
    dependencies: Optional[str] = None,
    framework_models: Optional[str] = None,
    debug: bool = False,
) -> None:
    """
    Run slicer4j.py once to produce the full trace / icdg log under out_dir.
    - backward_line: e.g., "MyClass:10" (required by slicer4j.py interface)
    - main_class_args or (test_class + test_method) must be provided.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = ["python3", str(slicer_script), "-j", str(jar), "-o", str(out_dir), "-b", backward_line]
    if framework_models:
        cmd.extend(["-mod", framework_models])
    if debug:
        cmd.append("-debug")
    if dependencies:
        cmd.extend(["-dep", dependencies])

    if main_class_args:
        cmd.extend(["-m", main_class_args])
    elif test_class and test_method:
        cmd.extend(["-tc", test_class, "-tm", test_method])
    else:
        raise ValueError("Either main_class_args or test_class/test_method must be provided")

    print(f"[slicer-run] {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=slicer_script.parent, capture_output=True, text=True)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr)
    if result.returncode != 0:
        raise RuntimeError(f"slicer4j.py failed with code {result.returncode}")


__all__ = ["run_slicer4j_once"]
