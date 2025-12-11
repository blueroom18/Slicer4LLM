- 现象：trace_full.log_icdg.log 和 trace.log_icdg.log 都只包含行 7/8/9 和 return(12) 的节点，没有行 10、11；static-log.log 也没有 10/11 的记录；function_slices.json 对 10/11 给出空节点列表；fntest_simp_03.jimple 里 `f4` 只剩三次 `staticinvoke` 和 `return`，完全没有 10/11 的赋值语句。

- 根因：在生成 Jimple/插桩的过程中，Soot 默认的 Jimple 构造与优化（如 jop、DCE/ULE 等）把“只写不读”的本地变量赋值视为死代码，直接删除了对 `d` 和 `e` 的赋值语句。插桩只能在 Soot 还存在的语句上加日志；语句被删掉后就没有对应的 `static-log` 条目，也没有运行时事件，所以 trace/DDG 里自然缺失 10/11。

- 证据：  
  - 反编译字节码（`javap -c -l`）显示编译产物原本包含对 `d`、`e` 的赋值，说明 javac 没删；  
  - Soot 生成的 Jimple（插桩前导出）已不包含 10/11，说明删除发生在 Soot 侧；  
  - trace 解压后只看到节点序列覆盖 6/7/8/9/11，而 10/11 无事件。

- 试过的缓解：尝试在 Soot 选项里关闭 DAE/ULE/jop 以保留死代码，但在当前 Soot 版本上禁掉这些阶段会在 `jb` 流水线报 “type inference failed” 崩溃，导致图模式生成失败，因此未能用该方法保留 10/11。

- 目前状态：使用默认 Soot 选项（能跑通，但继续删除死赋值），所以输出依旧缺少 10/11。要让 trace/DDG 出现 10/11，需要让语句对程序有可观测效果（如后续使用/打印 `d`、`e`），或找到不会触发 `jb` 类型推断异常的禁优化配置/版本。