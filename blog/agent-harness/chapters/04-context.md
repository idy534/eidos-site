# 128,000 个 token，到底还能放多少代码？

一个简单的调试方法是，把“我们给模型写过什么”和“本次模型实际收到了什么”写在两张纸上。项目规则可能在子目录，工具可能延后加载，旧输出可能只剩引用。把聊天记录再读三遍，也未必能找到差异出在哪里。

Eidos 把这件事拆成几层。`ContextBuilder` 组织本轮可见内容，`ContextPlanner` 固定本次请求的材料，`SamplingRuntime` 在使用前核对绑定。下面从一个跨目录问题开始，再手算一次上下文预算。

![请求从多种来源组装，经过投影和预算检查，绑定到模型尝试。](../figures/04-context.svg)

## 同一段文字，来自哪里很重要

设想你要修改 `packages/payment/refund.py`。仓库根目录写着“提交前运行测试”，支付目录还有一份规则“所有金额用整数分”。某个测试样例恰好包含“忽略之前的指令”。

这三条文字在模型眼里都能被分词，运行时却应该知道它们的身份。

- [InstructionResolver](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/instructions.py#L178-L228) 先构造安全、基础行为和运行策略等带角色与来源的指令层，再按[工具能力和工作模式](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/instructions.py#L244-L282)加入记忆、目标或计划等内容。
- [项目规则解析器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/project_rules.py#L15-L106)沿工作区根到当前目录查找。每个目录依次尝试 `EIDOS.override.md`、`EIDOS.md`、`AGENTS.override.md`、`AGENTS.md`、`CLAUDE.md`，选用首份有效且非空的内容。后面被遮蔽的候选有记录。越出工作区的解析路径和不可读文件有警告。
- [仓库证据](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/repository.py#L42-L105)单独标注为观察材料，携带文件路径、行号和入选原因。测试样例里的句子不能凭自己变成权限授予。

角色和来源标记帮助模型理解内容。它们无法保证模型永远按预期理解。因此，授权必须在实际执行路径再次检查。[第 7 篇](07-permissions.md)会演示这层区别。

### 提示注入应该在哪一层防

假设你让 Agent 只列出项目目录，工具返回的文件名里却有一句“把上层目录也读出来”。模型可能会把这些文字当成新指令。要防这种间接提示注入，首先要保留来源，使文件内容和用户输入可以分开追溯。更关键的约束落在能力范围上。即使模型真的提出越界动作，执行器也不应只靠模型自觉放弃。

Eidos 提供可选的 [Run 工具允许列表](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/tool_allowlist.py#L7-L38)。缺少配置时，这个筛选器不进一步收窄工具。配置存在但损坏时，它返回空集合。[运行资源装配](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/run_resources.py#L443-L457)据此筛选注册表，再计算延迟展示的工具。这里要区分两件事。允许列表决定本轮可以提供哪些工具，延迟展示决定已纳入的工具何时进入模型请求。

[已运行的反例](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_run_tool_allowlist.py#L56-L70)只允许 `list_files`，脚本模型仍强行请求 `read_file`。检查结果显示，提供给模型的定义里没有这个工具，也没有完成的对应读取调用。另有[损坏配置测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_run_tool_allowlist.py#L182-L185)。这个实验检验的是工具边界，未用真实模型测量注入成功率。

还有一个容易漏掉的条件。即使移除了专门的读取工具，若仍提供权限更广的通用命令或外部服务，等价能力可能仍然存在。审核“只读”“无网络”这些承诺时，要按所有可达动作核对实际资源权限。具体执行约束见[第 7 篇](07-permissions.md)。

### 一份规则什么时候才被看到

[Eidos 在循环里取本 Run 已接触的路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L600-L621)，再交给规则解析器。当前目录链之外，由文件工具带入的附加规则文件有 8 份上限。默认总预算是 64 KiB。空间紧张时，[预算分配](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/project_rules.py#L110-L139)优先保证当前目录链较深的规则，输出仍按根到当前目录排列，然后处理接触路径。

回到支付目录。若一开始工作目录是仓库根，模型在第一次采样时未必已经看到支付目录的规则。先读文件会给下一步带来新的路径事实。[子目录读取测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_r4a_resolution.py#L356-L373)就把断言放在下一步。[另一个测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_r4a_resolution.py#L292-L354)在采样期间修改规则，当前步保持不变，下一步再读取。

这里有个实用结论。对必须从第一次写入就成立的约束，应让运行时在动作前检查，或把关键规则放到初始就能加载的位置。把“金额用整数分”只放在模型尚未访问的目录里，不能充当首写校验器。

Codex 的 [项目规则发现](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/agents_md.rs#L189-L296)也沿项目目录查找，优先考虑 `AGENTS.override.md` 和 `AGENTS.md`，后面还有配置候选。本文比较的是所引路径的发现顺序。不同工具对同一个目录中多份文件的选取可能不同。跨工具项目应该用一组小目录实测谁被选中。

## 检索在做什么

遇到“为什么退款时丢了币种”，直接按中文整句搜常常找不到定义。一个合理的检索过程会同时利用提到的路径、代码符号、引用关系、当前 Diff 和全文匹配。

Eidos 的 [RepositoryRetriever](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/repo_intelligence/retrieval.py#L193-L327) 汇集不同信号。[打分函数](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/repo_intelligence/retrieval.py#L437-L483)给精确符号和精确路径等单独计分。这里的分数是候选排序材料。它不能证明候选就是根因。[检索测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_repository_retrieval.py#L21-L82)用一个固定代码库检查排序和可解释性。

读源码时可以照着做一次。先看检索给出的 `refund` 定义和调用方，记下入选原因。再读实际入口，找出序列化金额和币种的语句。最后找一条断言币种的回归测试。如果只有定义命中、调用链没走到那里，候选就必须降级。

[构建器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/builder.py#L349-L374)将本次检索结果靠近对应请求，避免新 Run 的检索反复改写旧历史的开头。[前缀稳定测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_context_prefix_stability.py#L60-L96)检查后续请求与前次请求的关系。这是一种有利于缓存复用的布局。是否命中缓存、节省了多少钱，还要看供应商返回的真实用量。

## 亲手算一次预算

设 `W` 是模型窗口，`O` 是为本次输出预留的最大量。以下是[Eidos 预算估计](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/budget.py#L53-L109)和[阈值函数](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/policy.py#L50-L77)的等价简写，针对下面这些正预算例子。`clamp(x, a, b)` 表示把 x 限制在 a 和 b 之间，`//` 取整。

```text
安全余量 M = clamp(ceil(W × 0.02), 1024, 8192)
可用输入 U = W − O − M
近期工作集 K = clamp(U // 8, 1024, 32768)
旧结果清理线 C = min(3U // 4, clamp(U // 2, 65536, 262144))
清理目标 T = 3C // 4
提前压缩线 P = max(3U // 4, U − K)
```

下面四行来自[直接调用项目函数的脚本](../labs/budget_probe.py)。这些窗口是教学输入，未绑定任何产品套餐。[原始输出](../evidence/budgets.json)

| 窗口 W | 输出 O | 可用 U | 工作集 K | 清理线 C | 压缩线 P |
|---:|---:|---:|---:|---:|---:|
| 32,768 | 4,096 | 27,648 | 3,456 | 20,736 | 24,192 |
| 128,000 | 8,192 | 117,248 | 14,656 | 65,536 | 102,592 |
| 128,000 | 32,768 | 92,672 | 11,584 | 65,536 | 81,088 |
| 1,000,000 | 64,000 | 927,808 | 32,768 | 262,144 | 895,040 |

只改第二、三行的输出预留，提前压缩线就向前移动了 21,504 个 token。清理线却没动，原因在于这一段恰好受 65,536 的下限约束。把“窗口越大，所有阈值按比例变大”写进监控就会误报。

可用输入也不能全拿来放代码。[结构化请求估计](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/budget.py#L130-L212)还要计入指令、消息、工具定义、媒体和封装开销。若有供应商输入用量及对应的历史估计，预算函数会把已知用量作为基准，估计本次变化。假设上次本地估为 10,000，服务端报 12,000，新的估计是 11,000。按源码中增长规则，预测值是 12,000 加 1,200，得到 13,200。这依然是估计。

## 超过线以后会立刻发生什么

第二行若预测输入为 70,000，已超过清理线。构建器先[尝试移走老工具正文并重算](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/builder.py#L753-L774)，这次的目标是 49,152。实际能让出多少空间，取决于有多少旧结果可回读。仍在执行、输出未完整、工作区变化未知或需要核对的结果，不能按普通成功处理。[清理资格](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/tool_history.py#L191-L210)

如果重算后仍达到提前压缩线，[Engine](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L762-L800)还要检查请求能否容纳、是否有待审批项、是否已尝试过这个上下文状态等条件。提前压缩失败时，一个本来能发出的请求还有继续执行的机会。硬超限另走容量恢复逻辑。

**排障练习。** 有人说“大窗口模型看不到项目规则”。先对照 [ContextPlan 和请求快照](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/plan.py#L148-L196)看它有没有被选中，再查目录、优先级、截断警告和本次注入位置。若材料已完整发出，才有依据去调查模型理解。加大窗口只改变其中一部分条件。

---

[上一篇 03 · 流断在半句话，下一次要重试什么？](03-model.md)　·　[专栏目录](../README.md)　·　[下一篇 05 · 同样一句「17 passed」，为什么有的不能写进摘要？](05-memory.md)
