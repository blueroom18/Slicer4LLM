# input a instance name
# e.g., fntest_simp_04
# accept the instance name as the first argument
instance_name=$1
#accept the begin row as the second argument
begin_row=$2
#accept the end row as the third argument
end_row=$3

cd /home/zzh/Research/slicer4LLM/testcase
python3 ../cli/function_slicer.py --source-file $instance_name/$instance_name.java --class-name $instance_name --method-name f4 --start-line $begin_row --end-line $end_row --jar $instance_name/$instance_name.jar --out-dir $instance_name/agg_out --main-class-args $instance_name
echo "Slicing completed for $instance_name from line $begin_row to $end_row."

# how to use this script:
# ./run_fn_slicer.sh fntest_simp_04 5 10
# how to make it executable:
# chmod +x run_fn_slicer.sh