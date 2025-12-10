下面是 **一份专门为 GPT-5.1-max-Codex / GitHub Copilot Chat 编写的“可直接执行任务说明书（Implementation Blueprint）”**。
它包含：

* **完整且正确的流程描述（替代你早期的错误流程）**
* **严格工程化的输入/输出字段**
* **对动态切片/DDG 的正确抽象**
* **明确代码模块划分**
* **风险提示 + 实现细节**
* **足够结构化，让 Copilot 完全能根据说明生成代码**

它是为 Slicer4LLM 项目编写的，兼容你给的仓库结构。

你可以直接把下面内容复制给 GPT-5.1-max-Codex，让它据此完成代码编写。

---

# ✅ **《Function-Level Dynamic Slicing: Implementation Blueprint for GPT-5.1-max-Codex》**

（Slicer4J 外部黑箱扩展，用于函数级行级切片）

---

# 🎯 **Overall Goal**

在 **仅运行一次 Slicer4J** 获取 **完整动态依赖图（DDG）** 的前提下，
对某个函数（method）中的每一行 Java 代码进行 **行级动态切片（line-level dynamic slicing）**，
使用 **DDG 图搜索** 而不是重复调用 Slicer4J，
最终生成一个 **函数级切片图（Function Slice Graph）**。

整个流程是 Slicer4J 的 **黑箱扩展**，不修改 Slicer4J 源码。

---

# 🧩 **Core Definitions**

## **1. DDG（Dynamic Dependence Graph）节点**

Slicer4J 输出的 icdg.log / icdg.json 中包含：

```
node_id
source_line
method
stmt        (Jimple statement)
exec_id     (execution order)
data_deps   (list of node_ids)
control_deps(list of node_ids)
```

这是算法使用的唯一节点类型。

**DDG node = 某条 Jimple 语句在一次真实运行中的动态执行实例。**

---

## **2. line_to_nodes 映射**

```
line_to_nodes: dict[int, set[node_id]]
```

表示某个 Java 行在程序执行过程中产生了哪些 DDG 节点。
可从 DDG 的 `source_line` 字段构建。

---

## **3. 行级切片 S(line)**

```
S(line) = union( backward_reachable(DDG_nodes_of(line)) )
```

无需 IR，不需重新运行 Slicer4J。

---

## **4. 去重逻辑（反向闭包去重）**

```
seen = set()          # 已覆盖的所有节点
result_slices = []    # 每一层的子切片（S(line)）
for line in reversed(fn_lines):
    S = slice(line)
    if S ⊆ seen:
        continue
    else:
        result_slices.append(S)
        seen |= S
```

这是函数切片的最小支配集合（minimal dominating slice partitions）。

---

# 🏗 **Target System Structure**

你需要在 Slicer4LLM 中加入以下模块：

```
Slicer4LLM/
 ├── slicer_runner/
 │     full_run_slicer4j.py        # 只运行一次 Slicer4J
 ├── ddg_parser/
 │     parse_ddg.py                # 解析 icdg.log / json
 │     build_line_to_nodes.py
 ├── slicing/
 │     slice_line.py               # backward slice
 │     slice_function.py           # 去重 + 合并
 ├── graph/
 │     build_function_graph.py     # 统一根节点 + 合并图
 └── cli/
       function_slicer.py          # 用户入口 CLI
```

---

# 📘 **Detailed Step-by-Step Pipeline**

---

# **Step 1 — Run Slicer4J once (global instrumentation + trace)**

命令示例（勿多次调用）：

```
python3 slicer4j.py \
    -j target.jar \
    -m <entry_method> \
    -o workspace/full_ddg
```

输出应包含：

* `icdg.json`（优先）
* 若没有 json，则解析 `icdg.log`、`trace.log`

**Do not** re-run slicer per line.

---

# **Step 2 — Parse DDG & Build Mappings**

### 输入：

`icdg.json` or `icdg.log`

### 输出：

```
ddg = {
    node_id: {
        "source_line": int,
        "method": str,
        "exec_id": int,
        "data_deps": [node_id],
        "control_deps": [node_id]
    },
    ...
}

line_to_nodes = {
    line_number: {node_id1, node_id2, ...}
}
```

### 功能要求：

* 按 node_id 构建全图
* 使用 source_line 字段构建 line_to_nodes
* 仅保留属于指定函数的方法的节点（method 字段）

---

# **Step 3 — Extract Function Lines (fn_lines)**

Given:

* source file path
* function signature
* start_line → end_line

构造：

```
fn_lines = [L_start, L_start+1, ..., L_end]
```

倒序传递到下一步。

---

# **Step 4 — Slice a Single Line (slice_line)**

算法：

```
def slice_line(line, ddg, line_to_nodes):
    seeds = line_to_nodes.get(line, {})
    result = set()
    stack = list(seeds)

    while stack:
        n = stack.pop()
        if n in result:
            continue
        result.add(n)

        deps = ddg[n]["data_deps"] + ddg[n]["control_deps"]
        for p in deps:
            if p not in result:
                stack.append(p)

    return result
```

注意：

* 只做 backward（上游）搜索
* data_dep + control_dep 必须都加入
* 搜索结果是 **动态节点集合**，不是 IR

---

# **Step 5 — Function-Level Slicing with Deduplication**

倒序处理：

```
seen = set()
function_slices = []

for line in reversed(fn_lines):
    S = slice_line(line)
    # 去重判断通过 node-level subset 判断
    if S ⊆ seen:
        continue
    else:
        function_slices.append((line, S))
        seen |= S
```

最终 `function_slices` 按逆序表示依赖层级，建议正序输出。

---

# **Step 6 — Build Final Function Slice Graph**

构造一个图对象（Graphviz / JSON）：

* 添加一个 root node，代表函数名
* 每个子切片 S_i 形成一个“子图”
* 找到 S_i 的“切片种子节点”（来自最初的 line_to_nodes[line]）
* 添加：

```
func_root → seed_node_of_S_i
```

最后输出：

* JSON
* 或 Graphviz dot
* 或 PDF 图

供 LLM 阅读。

---

# 🚧 **Risk Notes / Engineering Considerations**

1. **DDG 节点 ID 必须唯一且稳定**（icdg.json 满足此条件）
2. **line_to_nodes 映射必须使用 Slicer4J 的输出，不自造 IR 映射**
3. **控制流依赖必须包含，否则函数切片不完整**
4. **若函数内包含多次执行同一行，slice(line) 必须包括所有执行实例**
5. **去重必须基于 node-level，不是 line-level**

---

# 📦 **Minimal Expected IO Specification**

## Input:

```
{
  "workspace": "workspace/full_ddg/",
  "source_file": "src/main/java/.../A.java",
  "method": "foo(int)",
  "start_line": 23,
  "end_line": 47
}
```

## Output:

```
{
  "function_slices": [
      {"line": 47, "nodes": [...]},
      {"line": 44, "nodes": [...]},
      {"line": 39, "nodes": [...]},
      ...
  ],
  "graph_json": {...},
  "graph_dot": "digraph {...}"
}
```

---

# ✨ **Human Summary for Context (给未来阅读此规范的开发者）**

本规范实现了一个“函数级动态切片系统”，完全基于 Slicer4J 的 DDG 中间产物，不需修改 Slicer4J，也不需重复调用。
核心思想是：

* 一次运行 Slicer4J → 获取全局 DDG
* 每一行做 backward slice → S(line)
* 以动态节点集合为基础做去重
* 构造分层的函数切片图

这样的设计比“对每行单独运行 Slicer4J”的原始想法快 100 倍、正确性更高、也更符合动态切片理论。