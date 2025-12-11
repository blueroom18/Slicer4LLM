#!/usr/bin/env bash
cd ~/Research/slicer4LLM/DynamicSlicingCore/core/
mvn -Dmaven.test.skip=true clean install
cd ~/Research/slicer4LLM/Slicer4J/Slicer4J
mvn -Dmaven.test.skip=true clean install
echo "Environment restored."