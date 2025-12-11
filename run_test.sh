# first parameter: benchmark name
# second parameter: the row number for slicer
# third parameter: run all benchmarks or not (true/false) (default false)
# fouth parameter: whether to use the benchmark created by testcase_gen.sh (true/false) (default false)
#!/bin/bash

# path-to-benchmark: ~/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/Slicer4J/benchmarks/
BENCHMARKS_HOME_PATH="$HOME/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/Slicer4J/benchmarks"
# path-to-slicer4J: ~/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/Slicer4J/scripts/slicer4j.py
SLICER4J_HOME_PATH="$HOME/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/Slicer4J/scripts/slicer4j.py"
# path-to-slicer4LLM: ~/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/slicer4llm/collapse/function_collapse.py
SLICER4LLM_PY="$HOME/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/slicer4llm/collapse/function_collapse.py"
# path-to-testcase: ~/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/testcase/
TESTCASE_HOME_PATH="$HOME/Research/tmp/slicer_test_version_25-12-11/Slicer4LLM/testcase"
BENCHMARK_NAME=$1
ROW_NUM=$2
RUN_ALL=${3:-false}
USE_TESTCASE_GEN=${4:-false}

# Step 1: deicde whether to use testcase_gen.sh to create the benchmark
if [ "$USE_TESTCASE_GEN" = true ] ; then
    echo "Using our own java codes(for one file $BENCHMARK_NAME) to create the benchmark..."
    JAVA_FILE_PATH="$TESTCASE_HOME_PATH/$BENCHMARK_NAME.java"
    echo "Generating testcase for $JAVA_FILE_PATH ..."
    "$TESTCASE_HOME_PATH/testcase_gen.sh" "$JAVA_FILE_PATH" --force
else
    JAVA_FILE_PATH="$BENCHMARKS_HOME_PATH/$BENCHMARK_NAME"
    # use JAVA_FILE_PATH/pom.xml to generate the .jar file
    echo "Using existing benchmark at $JAVA_FILE_PATH"
    mvn -f "$JAVA_FILE_PATH/pom.xml" clean package -DskipTests
    # copy the generated .jar file to TESTCASE_HOME_PATH/BENCHMARK_NAME
    TARGET_DIR="$TESTCASE_HOME_PATH/$BENCHMARK_NAME"
    rm -rf "$TARGET_DIR"
    mkdir -p "$TARGET_DIR"
    # Find any produced jar under target/ (artifact version may vary)
    JAR_CAND=$(ls "$JAVA_FILE_PATH/target"/*.jar 2>/dev/null | head -n 1 || true)
    if [ -z "$JAR_CAND" ]; then
        echo "Jar file does not exist!"
        exit 1
    fi
    cp "$JAR_CAND" "$TARGET_DIR/$BENCHMARK_NAME.jar"

fi
BENCHMARK_PATH="$TESTCASE_HOME_PATH/$BENCHMARK_NAME"

# step 2: run slicer4j.py to generate the ddg and slice
python3 "$SLICER4J_HOME_PATH" \
    -j "$TESTCASE_HOME_PATH/$BENCHMARK_NAME/$BENCHMARK_NAME.jar" \
    -o "$TESTCASE_HOME_PATH/$BENCHMARK_NAME/out" \
    -b "$BENCHMARK_NAME:$ROW_NUM" \
    -m "$BENCHMARK_NAME"

# step 3: run function collapse
 python -m slicer4llm.collapse.function_collapse "$TESTCASE_HOME_PATH"/"$BENCHMARK_NAME"/out/slice-dependencies.log "$TESTCASE_HOME_PATH"/"$BENCHMARK_NAME"/out/agg_out/"$BENCHMARK_NAME"_result.json "$TESTCASE_HOME_PATH"/"$BENCHMARK_NAME"/out/agg_out/"$BENCHMARK_NAME"_result.pdf