下面是**修订后、直接可交付给 GitHub Copilot（GPT-5.1-max-Codex）实现的中文说明文档**。
已严格按你最新要求调整，重点强调：

* **只用 Slicer4J 的行级切片输出（trace_log / icdg）作为唯一输入信息**，绝不再“拉入额外的全局 DDG / IR 信息”；
* **先用一条 Slicer4J 命令生成 trace_log（示例已给出）**，然后用一个命令、一组固定且**仅三**个参数跑完剩下流程并产出 JSON + PDF；
* 算法以**向上（backward）遍历 trace_log**为核心，最终做**函数级别的节点聚合（collapse）**；实现上用 BFS 做“按调用实例合并”（并在内部做 SCC 减少环），但对外你只需知道它是“基于 trace 的 SCC/聚合”；
* 严格限定 CLI 参数：`input_path output_path "Filename:row"`（三项，不可再加）。

请把整段文本直接交给 Copilot —— 它应该能据此生成完整代码。

---

# 项目名称（短）

`slicer4llm-function-collapse`

# 总体需求（一句话）

基于 Slicer4J 对单行产生的行级切片输出（trace_log / icdg），做向上（backward）遍历并把行级 DDG 节点聚合为**函数级（函数调用实例级）节点**，输出 JSON 和一张表示函数级依赖的 PDF 图。流程分两步：先生成 Slicer4J 的 trace，然后用本工具一条命令完成剩余工作。

---

# 一、必须严格遵守的命令行与运行流程（用户手册风格）

## A. 先执行 Slicer4J（只需一次，示例命令）

> 目的：让 Slicer4J 对目标 Jar/程序做行级切片并输出 trace_log / icdg（后续工具仅使用这个输出）。

示例（根据你实际 Slicer4J 脚本路径替换）：

```bash
python3 /path/to/Slicer4J/scripts/slicer4j.py \
  -j /path/to/target.jar \
  -o /path/to/workspace/full_slice_output \
  -b <class:line> \
  -m "<method-name-or-class>" 
```

**说明**：以上仅为示例，Slicer4J 的具体参数按你本地脚本要求填写。关键点：运行后必须在 `workspace/full_slice_output` 下得到 `trace.log`、`icdg.log` 或 `icdg.json`，本工具只会读取这些文件。

---

## B. 运行本工具（**必须且仅**使用下面三个参数）

**命令行格式（严格）：**

```bash
python3 function_collapse.py <input_file_path> <output_file_path> "Filename:row"
```

* `input_file_path`：是 Slicer4J 输出目录或 Slicer4J 生成的 trace/ICDG 文件的路径（例如 `/path/to/workspace/full_slice_output` 或 `/path/to/workspace/full_slice_output/icdg.json`）。**工具应自动检测并优先使用 icdg.json，若不存在再解析 icdg.log/trace.log。**
* `output_file_path`：输出文件前缀路径（例如 `/home/zzh/Research/slicer4LLM/testcase/add/workspace/result`），程序会生成 `result.json` 以及 `result.pdf`（Graphviz 渲染）。
* `"Filename:row"`：引号内格式严格为 `文件名:行号`，例如 `"add.java:6"`。指明用户关注的源文件并以该行作为切片起点（seed）。该字符串仅用于在 trace 中定位起点节点（seed nodes）。**不要添加更多参数**。

**工具必须拒绝或忽略额外 CLI 参数。**

---

# 二、输入文件格式与定位起点的规则（严格、单一来源）

* **唯一数据来源**：Slicer4J 的输出日志（`icdg.json` 首选；若无则为 `icdg.log` / `trace.log`）。
* DDG 节点期望包含字段（若日志缺某些字段，工具要尽量构造，但首选从 Slicer4J 读取）：

  * `node_id`（唯一标识）
  * `method`（函数名或全限定名）
  * `source_file`（源文件名）
  * `source_line`（源行号）
  * `thread_id`
  * `invocation_id` 或 能表示“同一次函数调用实例”的信息（如果没有 invocation_id，工具必须通过 method entry 的时序在 trace 中自动编号生成 invocation_id；详细策略见下）
  * `out_edges` / `in_edges`（每条依赖边包含 `edge_type`：data / control / temporal，以及目标/来源 node_id）

**严格约束**：工具**只**使用这些 trace/ICDG 信息，**不得**引入或依赖额外的静态 IR/全局 DDG 文件以扩大分析范围（避免莫名其妙的无关节点参与聚合）。

---

# 三、定位 seed 节点（从 trace 找起点）

* 使用 `Filename:row`（如 `add.java:6`）在 icdg 中找出所有满足 `source_file==Filename AND source_line==row` 的节点集合，这些节点即为**seed nodes**。
* 如果找不到任何 seed，工具应报错并退出（提示“找不到对应行的动态执行节点，请确认该行在本次trace中被执行”）。
* 有多个 seed 时，工具以这些 seed 为起点，分别进行向上遍历并合并其 reachable 节点（最终在同一函数级图内处理）。

---

# 四、构建向上子图（严格：仅用 trace 的上游边）

**算法说明（要给 Copilot 精确实现）**：

1. **读取 trace / icdg，构建内存 DDG 表示**

   * `ddg_nodes: dict[node_id -> node_struct]`
   * 每个 node_struct 含 `node_id, method, source_file, source_line, thread_id, invocation_id, in_edges(outgoing false), out_edges`（注意：对于 backward traversal，我们使用 `in_edges` 指向影响该节点的上游节点）

2. **从 seed nodes 做向上搜索（backward）**

   * BFS/DFS 均可，但**必须**向上（即沿 `in_edges` 方向）遍历到所有能到达 seed 的节点（被 seed 依赖的上游节点）。
   * 只收集这些被 seed 覆盖的节点及它们之间的边，生成 **sub_ddg**（这正是你所谓“只基于 Slicer4J 的行级切片结果往上游分析”）。

3. **注意：此处**不要**把全局 DDG（trace 全部节点）直接带入！** 只保留从 seed 向上可达的节点集合和相关边。

---

# 五、在向上子图上做函数级聚合（严格的合并条件）

**合并判定（必须严格实现）：**

* 定义 `call_key(node) = (node.method, node.thread_id, node.invocation_id)`。

  * 如果日志没有 `invocation_id`，请在 parser 中实现：**按方法 entry 事件的出现顺序在同一线程内对该 method 分配连续编号**，该编号作为 `invocation_id`。这是唯一允许的“补全”策略。
* 在向上子图遍历过程中（BFS），**当子节点的 `call_key` 与其父节点的 `call_key` 完全一致**时，把该子节点**合并（collapse）进父节点所属的函数级聚合节点**。

  * “完全一致”必须要求所有三项相等（method, thread_id, invocation_id）。
* 若 `call_key` 不一致，则在函数级图上建立从父函数级节点到子函数级节点的**函数级依赖边**（边应保留原始 edge_type/权重统计）。

**实现细节（BFS 合并）：**

* 初始化：为每个 seed 的 `call_key` 创建一个 `FunctionNode`（函数级聚合节点），并把 seed node 加入该 FunctionNode 的 `ddg_nodes` 集合与 `source_lines` 集合。
* 使用队列保存 `(current_ddg_node, owner_function_node)` 对进行 BFS：

  * 取队头 `(u, F_u)`，遍历 `in_edges` 中的每个上游节点 `p`：

    * 计算 `call_key(p)`：

      * 若等于 `F_u` 的 `call_key`：`F_u.add_ddg_node(p)`，并把 `(p, F_u)` 推入队列（继续沿同一函数实例内部向上扩展）。
      * 否（不等）：若 `call_key(p)` 在 `func_nodes` 映射中尚不存在则创建新的 `FunctionNode`；在 `F_u` 与 `F_p` 之间建立函数级边（并保留该跨函数边的类型统计）；然后把 `(p, F_p)` 推入队列。
* 继续直到队列空。此时你得到一个函数级图（节点为 FunctionNode，边为函数级依赖）。

**额外要求**：

* 在合并过程中统计并保存每个 FunctionNode 的内部边统计（`data`、`control`、`temporal`），以及被合并的 `ddg_node_ids` 和 `source_lines` 列表（集合形式）。
* 所有函数级边也需要记录跨函数边的原始 edge types 列表或计数（便于后续 JSON / 可视化）。

---

# 六、关于 SCC（你提到要 SCC）：如何兼容

* 虽然按调用实例合并通常能消除大部分冗余，你仍要求“用 SCC 做一步收缩以稳定环/强连通部分”。实现建议：

  * 在构建 sub_ddg（向上子图）后，**先在 sub_ddg 上做 SCC（Tarjan）**，将 sub_ddg 的强连通组件收缩成超节点（这一步是可选但推荐，以保证后续 BFS/合并在有循环依赖时更稳定）。
  * 然后在收缩后的图上再按 `call_key` 做 BFS 合并（与上面算法一致）。
* **注意**：SCC 仅在 sub_ddg 层面做（即只在 seed 上游可达子图中做），**不是**在全局 trace 上做，仍满足“只基于 Slicer4J 的切片结果”的原则。

---

# 七、输出要求（必须生成 JSON 与 PDF）

当聚合完毕后，工具**必须**输出两个文件（以 `output_file_path` 为前缀）：

1. `<output_file_path>.json`（必需）—— 函数级图的 JSON 表示，字段严格如下：

```json
{
  "function_nodes": [
    {
      "id": "add#0#12",            // format: method#invocation_id#thread_id
      "method": "add",
      "thread_id": 12,
      "invocation_id": 0,
      "source_lines": [3,4,5,6],
      "ddg_nodes": [21,22,30,40],
      "internal_edge_count": {"data": 28, "control": 3, "temporal": 14}
    },
    ...
  ],
  "function_edges": [
    {
      "from": "add#0#12",
      "to": "f1#1#12",
      "edge_count": {"data": 3, "control": 1}
    },
    ...
  ],
  "meta": {
    "seed": "add.java:6",
    "generated_by": "function_collapse.py v1",
    "slicer4j_trace_path": "/path/to/icdg.json"
  }
}
```

2. `<output_file_path>.pdf`（必需）—— 函数级依赖图的可视化 PDF（Graphviz 渲染）。

   * 每个 FunctionNode 作为一个 box，显示 `id`, `method`, `source_lines`（摘要，如 `3-6`），以及 `internal_edge_count` 的小表。
   * 每条函数边显示 `edge_count`（data/control counts）。
   * Graphviz DOT 必须先生成，然后转为 PDF（`dot -Tpdf`）。

---

# 八、错误处理与边界条件（必须实现）

* 若找不到 Slicer4J 输出（路径无效或无 icdg/trace），工具应报错并退出（返回非零码），提示“找不到 Slicer4J 输出文件，请先运行 Slicer4J”。
* 若 `Filename:row` 无 seed nodes，工具应提示“未在 trace 中找到指定源行的执行记录”并退出（非零码）。
* 若 trace 中无 `invocation_id` 字段，工具**必须**基于 method entry 事件在同线程内生成 `invocation_id`（按出现次序），并将该补全信息写入输出 JSON 的 meta 字段（说明作了补全）。
* 工具应记录并在 JSON meta 区域写入 Slicer4J 命令、解析时间、节点统计（总 ddg_nodes、函数节点数等）。

---

# 九、性能与正确性优先级（给 Copilot 的实现建议）

* **优先保证正确性**：即完全基于 Slicer4J trace 的向上子图与 call_key 合并规则；不要做任何启发式剪枝或引入外部数据以提高速度。
* 性能优化（可选）：

  * 在解析大型 trace 时流式解析（generator）而不是一次性载入全部内存；
  * 在 BFS 时维护 visited 集合避免重复处理；
  * SCC 用 Tarjan，线性时间。
* 但上述优化**不得**改变合并判定逻辑或扩大输入范围。

---

# 十、Copilot 要实现的文件与函数（明确到函数名）

请 Copilot 在仓库 `slicer4llm/` 下生成如下文件和关键函数（函数签名要一致）：

1. `parse_ddg/parser.py`

   * `def load_icdg(path) -> (ddg_nodes_dict, meta_info)`

     * 解析 icdg.json / icdg.log / trace.log，返回 `ddg_nodes` 字典（node_id -> node_struct）和 meta 信息（包括是否补全了 invocation_id）。
   * `def build_in_edges(ddg_nodes)`

     * 确保每个 node 有 `in_edges` 字段（便于向上遍历）。

2. `collapse/function_collapse.py`

   * `def collapse(input_path: str, output_prefix: str, seed_spec: str) -> None`

     * 主入口；完全实现上面算法（向上子图 + SCC（子图） + BFS 按 call_key 合并 + 写 JSON + 生成 PDF）。
   * `def find_seed_nodes(ddg_nodes, seed_spec) -> list[node_id]`
   * `def backward_subgraph(ddg_nodes, seed_nodes) -> sub_ddg_nodes`
   * `def tarjan_scc(sub_ddg_nodes) -> scc_graph`（对 subgraph 做 SCC 并返回收缩图）
   * `def aggregate_by_call_key(scc_graph_or_subgraph) -> function_graph`（BFS合并）
   * `def write_json(function_graph, output_prefix)`
   * `def render_pdf(function_graph, output_prefix)`（生成 dot 再转 pdf）

3. `main.py`

   * 解析 CLI（严格三个参数），调用 `collapse()`，并对异常做友好提示。

---

# 十一、示例（用户使用流程：copy-paste）

1. 运行 Slicer4J（示例）：

```bash
python3 /path/to/Slicer4J/scripts/slicer4j.py -j /path/to/target.jar -o /tmp/slice_out -b add:6 -m "add"
```

2. 运行本工具（一次命令完成剩余）：

```bash
python3 function_collapse.py /tmp/slice_out /tmp/slice_out/result "add.java:6"
```

成功后得到：

* `/tmp/slice_out/result.json`
* `/tmp/slice_out/result.pdf`

---

# 十二、额外提示（给 Copilot 做代码时的最后提醒）

* **严格限制 CLI 参数**（拒绝/忽略额外参数）。
* **所有逻辑必须基于 Slicer4J 的 trace/ICDG 输出**，切记：**不要把其它静态 IR 或全局 DDG 加进来**，以免产生无关节点影响聚合。
* 当你在实现 `invocation_id` 补全策略时，把补全信息写入 JSON meta（以便审计）。
* Graphviz 的节点标签请简洁但包含 `id`, `method`, `lines`（如 `3-6`）和 `internal_edge_count` 摘要。