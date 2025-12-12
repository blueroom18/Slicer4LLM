#!/usr/bin/env bash

set -euo pipefail

# parameter1: testcase name
# parameter2: slicing criterion in format: ClassName:lineNumber
# parameter3: main class (-m); defaults to testcase name when omitted

SLICER4J_ROOT="$HOME/Research/slicer4Function/Slicer4LLM/Slicer4J"
SLICER_SCRIPT="$SLICER4J_ROOT/scripts/slicer4j.py"
TESTCASE_ROOT="$HOME/Research/slicer4Function/Slicer4LLM/testcase"

TESTCASE_NAME=${1:?"Missing testcase name"}
SLICE_CRITERION=${2:?"Missing slicing criterion"}
MAIN_CLASS=${3:-$TESTCASE_NAME}

TESTCASE_BENCHMARK_DIR="$SLICER4J_ROOT/benchmarks/$TESTCASE_NAME"

# if find a jar in the $TESTCASE_BENCHMARK_DIR/, use it directly
JAR_IN_BENCHMARK_DIR=$(find "$TESTCASE_BENCHMARK_DIR" -maxdepth 1 -name "*.jar")
echo $JAR_IN_BENCHMARK_DIR
if [ -n "$JAR_IN_BENCHMARK_DIR" ]; then
    echo "[run_test] Found existing jar $JAR_IN_BENCHMARK_DIR for benchmark $TESTCASE_NAME, copying to testcase dir."
    TARGET_CASE_DIR="$TESTCASE_ROOT/$TESTCASE_NAME"
    mkdir -p "$TARGET_CASE_DIR/out"
    cp "$JAR_IN_BENCHMARK_DIR" "$TARGET_CASE_DIR/$TESTCASE_NAME.jar"
    echo "[run_test] Running slicer for $TESTCASE_NAME with criterion $SLICE_CRITERION (main=$MAIN_CLASS)..."
else
    echo "[run_test] Building benchmark $TESTCASE_NAME via Maven..."
    mvn -f "$TESTCASE_BENCHMARK_DIR/pom.xml" clean package

    ARTIFACT_ID=$(xmllint --xpath "/*[local-name()='project']/*[local-name()='artifactId']/text()" "$TESTCASE_BENCHMARK_DIR/pom.xml")
    VERSION=$(xmllint --xpath "/*[local-name()='project']/*[local-name()='version']/text()" "$TESTCASE_BENCHMARK_DIR/pom.xml")
    JAR_FILE="$TESTCASE_BENCHMARK_DIR/target/$ARTIFACT_ID-$VERSION.jar"

    TARGET_CASE_DIR="$TESTCASE_ROOT/$TESTCASE_NAME"
    mkdir -p "$TARGET_CASE_DIR/out"
    cp "$JAR_FILE" "$TARGET_CASE_DIR/$TESTCASE_NAME.jar"
    # cp -r "$TESTCASE_BENCHMARK_DIR/src/main/java " "$TARGET_CASE_DIR/src"
fi

echo "[run_test] Running slicer for $TESTCASE_NAME with criterion $SLICE_CRITERION (main=$MAIN_CLASS)..."
python3 "$SLICER_SCRIPT" \
    -j "$TARGET_CASE_DIR/$TESTCASE_NAME.jar" \
    -o "$TARGET_CASE_DIR/out" \
    -b "$SLICE_CRITERION" \
    -m "$MAIN_CLASS"