python3 /home/zzh/Research/slicer4LLM/Slicer4J/scripts/slicer4j.py -j /home/zzh/Research/slicer4LLM/testcase/fntest_simp_04/fntest_simp_04.jar -o /home/zzh/Research/slicer4LLM/testcase/fntest_simp_04/out -b fntest_simp_04:11 -m "fntest_simp_04"

echo "$SLICER4J_SCRIPT" = /home/zzh/Research/slicer4LLM/Slicer4J/scripts/slicer4j.py 
echo "$TESTCASE_DIR" = /home/zzh/Research/slicer4LLM/testcase

```
cd /home/zzh/Research/slicer4LLM/testcase && python3 ../cli/function_slicer.py --source-file fntest_simp_05/fntest_simp_05.java --class-name fntest_simp_05 --method-name f4 --start-line 6 --end-line 14 --jar fntest_simp_05/fntest_simp_05.jar --out-dir fntest_simp_05/agg_out --main-class-args fntest_simp_05
```