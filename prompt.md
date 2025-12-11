下面是一份**完全可直接交给 GitHub Copilot（GPT-5.1-max-Codex）阅读并生成代码的说明文档**。
内容包括：

* 总需求
* 实现目标
* 程序结构说明
* 完整算法流程
* 所有需要的字段格式
* 对你原方案的纠错
* Copilot 可以直接按此文档编程

**全文中文、无废话、无比喻、技术风格清晰明确。**

你可以把这一份文档复制到仓库 README 或 `.md` 文件，让 Copilot 直接按此编码。

---

# 📘 **基于 Slicer4J 行级切片结果构建函数级依赖图：开发说明文档（提供给 GitHub Copilot 用）**

## 一、总体目标（让 Copilot 先理解需求）

本项目的目标是在保持 Slicer4J 完全黑箱使用的基础上（不修改 Slicer4J 本身），将一次行级切片输出的 DDG 子图，进一步转换为 **函数级别的依赖图（Function-Level Dynamic Dependence Graph）**。

最终输出的函数级图（FDG）应满足：

* 每一个“函数级节点”代表某个函数在一次调用中的所有动态执行节点的聚合。
* 节点内部含有：

  * 所属函数名
  * 调用实例编号（invocation_id）
  * 线程 ID
  * 被聚合行号集合
  * 被聚合 DDG 节点 ID 列表
  * 内部依赖边的统计信息（data/control/temporal count）
* 函数级节点之间保留跨函数的依赖边（即 DDG 中跨调用上下文的边）。

**注意：此算法只对 Slicer4J 的 DDG 子图进行后处理，不需要修改 Slicer4J 本体，不需要额外的动态插桩。**

---

# 二、适用输入格式

Slicer4J 的行级切片会生成 DDG 节点数据（通常在 trace log 或 icdg log 里）。
我们假定 DDG 节点已经被解析成如下 Python 对象结构（或 JSON 结构）：

```json
{
  "node_id": 123,
  "method": "add",
  "source_line": 6,
  "thread_id": 12,
  "invocation_id": 1,
  "deps": [
     {"type": "data", "to": 100},
     {"type": "control", "to": 101}
  ]
}
```

如果 Slicer4J 未提供 `invocation_id`，需要通过“method entry event 出现次数”自己编号，Copilot 按文档实现即可。

---

# 三、整体程序结构（提供给 Copilot）

推荐的程序结构：

```
slicer4llm/
 ├── parse_ddg/
 │     ├── parser.py              # 负责解析 Slicer4J 输出，生成 DDG 节点列表
 ├── collapse/
 │     ├── function_collapse.py   # 负责本说明文档的功能：函数级缩点
 ├── models/
 │     ├── ddg_node.py            # DDGNode 数据结构
 │     ├── func_node.py           # FunctionNode 数据结构
 ├── output/
 │     ├── ...                    # 输出函数级图，用 JSON 或 DOT
 └── main.py                      # 调用 parser 和 collapse 完成整个流程
```

Copilot 应严格按照以上模块结构生成代码。

---

# 四、函数级缩点核心思想（纠正原方案）

对原方案的纠错：

1. **不能只按方法名判断“同一个函数实例”**
   → 必须使用 `(method, thread_id, invocation_id)` 三元组严格判断是否是同一次调用实例。

2. **不需要再对函数内多行做多次切片（动态切片已包含所有需要信息）**
   → 一次行级切片输出是足够的。

3. **不需要再处理 IR 层面**
   → 动态 DDG 已包含行号、方法、调用实例、依赖边。

4. **缩点不能仅依赖父子节点方法名是否相同**
   → 必须严格匹配调用上下文：
   `method, thread_id, invocation_id` 全部一致才允许缩点。

---

# 五、函数级缩点算法（写给 Copilot 的关键部分）

下面为 Copilot 应严格照着实现的算法伪代码。

---

## 5.1 定义“函数调用实例标识 Key”

```python
def call_key(ddg_node):
    """Return a tuple uniquely identifying a function-call instance."""
    return (ddg_node.method, ddg_node.thread_id, ddg_node.invocation_id)
```

---

## 5.2 FunctionNode 数据结构（最终函数级图的节点）

```python
class FunctionNode:
    def __init__(self, method, thread_id, invocation_id):
        self.method = method
        self.thread_id = thread_id
        self.invocation_id = invocation_id

        self.source_lines = set()
        self.ddg_nodes = set()

        self.internal_edge_count = {
            "data": 0,
            "control": 0,
            "temporal": 0
        }

        self.children = set()  # outgoing edges
        self.parents = set()   # incoming edges
```

Copilot 需要完全按此结构实现。

---

## 5.3 主算法：Function-Level Collapse（BFS）

```python
def collapse_to_function_level(ddg_nodes, root_id):
    """
    ddg_nodes: dict[node_id → DDGNode]
    root_id: slice criterion node id
    """
    root_ddg = ddg_nodes[root_id]
    key = call_key(root_ddg)

    # 映射: 调用实例 key → FunctionNode
    func_nodes = {}

    # 为 root 创建第一个 function-level 节点
    fn_root = FunctionNode(*key)
    func_nodes[key] = fn_root
    fn_root.add_ddg_node(root_ddg)

    # BFS 队列
    queue = collections.deque([(root_ddg, fn_root)])

    while queue:
        current_ddg, current_fn = queue.popleft()

        for (edge_type, child_id) in current_ddg.out_edges():
            child_ddg = ddg_nodes[child_id]
            child_key = call_key(child_ddg)

            if child_key == (current_fn.method,
                             current_fn.thread_id,
                             current_fn.invocation_id):
                # 合并到同一个函数实例
                current_fn.add_ddg_node(child_ddg)
                current_fn.update_internal_edge(edge_type)
                queue.append((child_ddg, current_fn))
            else:
                # 新的函数实例 → 创建函数级节点
                if child_key not in func_nodes:
                    fn_new = FunctionNode(*child_key)
                    func_nodes[child_key] = fn_new
                else:
                    fn_new = func_nodes[child_key]

                # 增加跨函数依赖边
                current_fn.children.add(fn_new)
                fn_new.parents.add(current_fn)

                # 将 child_ddg 作为新 BFS 根
                fn_new.add_ddg_node(child_ddg)
                queue.append((child_ddg, fn_new))

    return func_nodes
```

**注意事项：**

* 必须从 DDG 根节点开始 BFS，以保持动态依赖方向。
* 必须在合并前判断调用实例 key。
* 跨函数边不应丢失其类型（可进一步扩展 edge metadata）。

---

# 六、FunctionNode.add_ddg_node 的定义

```python
def add_ddg_node(self, ddg_node):
    self.source_lines.add(ddg_node.source_line)
    self.ddg_nodes.add(ddg_node.node_id)
```

---

# 七、FunctionNode.update_internal_edge

```python
def update_internal_edge(self, edge_type):
    if edge_type in self.internal_edge_count:
        self.internal_edge_count[edge_type] += 1
```

---

# 八、输出格式（给 Copilot 明确格式）

最终函数级图输出建议采用 JSON：

```json
{
  "function_nodes": [
    {
      "method": "add",
      "thread_id": 12,
      "invocation_id": 0,
      "source_lines": [3,4,5,6],
      "ddg_nodes": [21,22,30,40],
      "internal_edge_count": {
        "data": 28,
        "control": 3,
        "temporal": 14
      },
      "children": ["mul#0#12", "print#0#12"],
      "parents": []
    }
  ]
}
```

其中节点 ID 由 `(method#invocation#thread)` 构成，方便 LLM 分析。

---

# 九、对 LLM 调试友好的信息（强制要求保留）

为了让 LLM 能分析结果，必须在节点里保留：

1. `source_lines`
2. `ddg_nodes`
3. `internal_edge_count`
4. 入/出边节点 ID
5. `method/thread/invocation` 三件套

Copilot 需确保这些字段写入输出 JSON。

---

# 十、最终说明（给 Copilot）

1. **不要调用 Slicer4J；假定 DDG 已解析好。**
2. **专注本算法：函数级缩点。**
3. **必须严格使用 `(method, thread_id, invocation_id)` 判定同一次调用。**
4. **必须以 BFS 方式遍历 DDG，维护跨函数依赖边。**
5. **必须提供 JSON 输出。**
6. **不得重新发明或改动算法核心逻辑。**

按此文档编写完整代码后，即可实现目标。

---

# 如果你愿意，我可以直接：

* 写一个完整的 Python 项目骨架
* 写一个 `function_collapse.py` 标准实现
* 写一个测试样例（可解析你自己的 Slicer4J 输出）
* 写一份给 Copilot 的 prompt

需要哪一个可以告诉我。
