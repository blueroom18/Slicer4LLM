#!/usr/bin/env bash
# Create a testcase folder under `testcase/` from a single Java source file.
# Usage: testcase_gen.sh /path/to/MyTest.java [--force]

set -euo pipefail

usage() {
  echo "Usage: $0 /path/to/File.java [--force]"
  exit 1
}

if [ "$#" -lt 1 ]; then
  usage
fi

JAVA_SRC="$1"
shift || true
FORCE=0
while [ "$#" -gt 0 ]; do
  case "$1" in
    --force) FORCE=1; shift ;;
    -h|--help) usage ;;
    *) echo "Unknown option: $1"; usage ;;
  esac
done

if [ ! -f "$JAVA_SRC" ]; then
  echo "Java source file not found: $JAVA_SRC" >&2
  exit 2
fi

SRC_REALPATH=$(readlink -f "$JAVA_SRC")
SRC_BASENAME=$(basename "$SRC_REALPATH")
NAME_NO_EXT=${SRC_BASENAME%.java}
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)
TARGET_DIR="$SCRIPT_DIR/$NAME_NO_EXT"

if [ -e "$TARGET_DIR" ] && [ "$FORCE" -ne 1 ]; then
  echo "Target testcase dir already exists: $TARGET_DIR" >&2
  echo "Pass --force to overwrite." >&2
  exit 3
fi

echo "Creating testcase at: $TARGET_DIR"
rm -rf "$TARGET_DIR"
mkdir -p "$TARGET_DIR"

# Copy java file
cp "$SRC_REALPATH" "$TARGET_DIR/$SRC_BASENAME"

# Create common subdirectories observed in existing testcases
mkdir -p "$TARGET_DIR/build"
mkdir -p "$TARGET_DIR/out"
mkdir -p "$TARGET_DIR/out_fc_all"
mkdir -p "$TARGET_DIR/out_fc"
mkdir -p "$TARGET_DIR/out_slice_fc"
mkdir -p "$TARGET_DIR/out_slice_no_fc"
mkdir -p "$TARGET_DIR/out_fc_all_md2"
mkdir -p "$TARGET_DIR/out_fc_all_nomd"
mkdir -p "$TARGET_DIR/out_fc_all_row9"

# Create a simple test.txt marker
cat > "$TARGET_DIR/test.txt" <<EOF
$SRC_BASENAME
EOF

echo "Scaffold created. Attempting to compile and jar the class (if javac available)."
pushd "$TARGET_DIR" >/dev/null
COMPILE_OK=0
if command -v javac >/dev/null 2>&1; then
  if javac -d build "$SRC_BASENAME"; then
    COMPILE_OK=1
    if command -v jar >/dev/null 2>&1; then
      jar cf "${NAME_NO_EXT}.jar" -C build . || true
    fi
  else
    echo "javac failed for $SRC_BASENAME (compile errors), leaving source in place." >&2
  fi
else
  echo "javac not found in PATH; skipping compile." >&2
fi
popd >/dev/null

echo "Done. Testcase directory: $TARGET_DIR"
if [ "$COMPILE_OK" -eq 1 ]; then
  echo "Compiled and jar created at: $TARGET_DIR/${NAME_NO_EXT}.jar" || true
fi

exit 0
