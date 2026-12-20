# 同样要等人确认，四种运行时把边界放在哪里？

我做了一个特别小的实验。准备一个计数器，记录动作发生了几次。先让任务走到“要继续吗”，交还控制权，再回答“不”。最后，计数器是多少？

有三个经过实测的答案，分别是 **2、1 和 0**。三组用的是同一个版本的 LangGraph，同一种检查点配置，差别只在于把一行代码放在哪里。这个例子比功能对勾表更适合开始一场 Harness 比较。

![把计数放在中断前、独立的前置节点或同意之后，拒绝恢复分别产生两次、一次和零次计数。](../figures/17-graph.svg)

## 先约定比较单位

Eidos、Codex 和 DeepSeek Harness 在本文中作为完整的 Agent 运行实现来读。LangGraph 是可以用来构造运行流程的图执行框架。Claude Agent SDK Python 与 Anthropic Sandbox Runtime 只拿来比较公开组件的接入点。把框架、SDK、沙箱和完整产品放进一张“总分榜”，会奖励默认功能多的产品，也会掩盖应用作者必须承担的责任。

[版本清单](../evidence/revisions.json)固定了本文读到的每一个仓库版本。Eidos 有本地测试和故障实验，LangGraph 有下面的节点实验。DeepSeek Harness 运行了[压缩选区实验](05-memory.md)，其余判断来自源码。Codex 和两项 Anthropic 组件只做静态源码比对。本文没有运行这些对照项目的完整客户端，也没有依据 SDK 猜测闭源内部实现。

## 第一场，恢复到底从哪一行继续

下面是三个图的缩写。`count` 只往一个独立列表里增加一项。列表故意放在图状态之外，以便看见重复执行。没有真实发送、扣费或其他外部服务。

```python
# A  同一个节点
count()
approved = interrupt("continue?")

# B  两个节点，前一个节点完成后再进入确认节点
prepare_node = count
confirm_node = lambda state: interrupt("continue?")

# C  同一个节点，先拿到回答
approved = interrupt("continue?")
if approved:
    count()
```

这段展示调用顺序，省略了图的构造和返回类型。完整可运行版本见 [graph_probe.py](../labs/graph_probe.py)。实验使用 LangGraph 1.3.5、langgraph-checkpoint 4.4.1、`InMemorySaver` 和 `durability="sync"`。图中断后，用同一个线程标识和 `Command(resume=...)` 恢复。每格是累计调用次数。

| 布局 | 第一次暂停时 | 回答同意后 | 回答拒绝后 |
|---|---:|---:|---:|
| A · 同节点，先计数 | 1 | 2 | 2 |
| B · 前置节点计数 | 1 | 1 | 1 |
| C · 同节点，同意后计数 | 0 | 1 | 0 |

[六组原始记录](../evidence/graph.json)可独立核对。每种布局的同意和拒绝用两次全新的图实例。这里测的是同进程内的中断恢复，内存存储也没有被当成跨进程持久库。

[interrupt 的契约](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/langgraph/langgraph/types.py#L976-L998)规定，恢复会从发生中断的节点开头再次执行。它按任务内的中断次序匹配之前的回答。[实际取值代码](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/langgraph/langgraph/types.py#L1086-L1121)使用计数器选择对应的恢复值，找不到才抛出中断。这解释了 A。第二次进入节点时，即使最后会收到拒绝，前面的 `count` 也已经重新执行。

B 把计数放进独立完成的节点，恢复这次暂停时没有再做一次。但它依旧在批准前发生过。**避免重复执行和等待授权是两个独立条件。** 如果动作必须先获得同意，三个示例里只有 C 符合预期。即使选了 C，还要处理同意后动作成功、结果保存前进程退出的窗口。

### 图检查点保存到哪里

[CheckpointTuple](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/checkpoint/langgraph/checkpoint/base/__init__.py#L148-L155)里有检查点、元数据、父配置及待处理写入。存储接口分别暴露[检查点和中间写入](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/checkpoint/langgraph/checkpoint/base/__init__.py#L309-L350)。[执行循环](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/langgraph/langgraph/pregel/_loop.py#L492-L568)根据持久化配置收集并提交写入。[非显式重放的恢复路径](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/langgraph/langgraph/pregel/_loop.py#L869-L910)可以把已有输出还给已成功的任务。普通恢复和有意回到旧位置重放要区别对待。

[Durability 定义](https://github.com/langchain-ai/langgraph/blob/a17c5dc0f228aeec0306ff935080b1a8479b1ea2/libs/langgraph/langgraph/types.py#L100-L106)还区分同步、异步和退出时持久化。同步模式在下一步前等待保存，异步模式允许和下一步重叠，退出模式将保存推迟。存储时机改变了故障后能拿到多少进度。它没有自动替外部工单系统提供去重。

### Eidos 在同一问题上选择了什么

Eidos 的 [PlanningRepository](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/planning.py#L269-L321)把问题绑定于 Run 和工具记录，回答后恢复原 Run 的调度。[这条测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_planning.py#L115-L150)检查同一回答的重复提交。对于有副作用的本地文件动作，[执行控制器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L408-L436)和[恢复查询](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L145-L178)还把意图、工具和尝试纳入判断。

[第 9 篇](09-recovery.md)实际切断了 Python 子进程，显示已提交的工具结果可以带到后续请求，未决写入会暴露核对标记。和直接把外部动作放进一个可重入的普通节点相比，Eidos 为内置工具准备了更具体的记录和默认处理。代价是每种工具、恢复分支和状态迁移都需要持续维护。图框架的使用者也可以自行加入相同的业务约束。

这两个实验故障条件不同。一个是人工中断，一个是进程退出。它们帮助我们区分恢复单位，没有给出两个产品的故障率排名。

## 第二场，模型不再调用工具，谁决定停止

| 实现 | 顺着源码往哪里走 | 这个位置解决什么问题 |
|---|---|---|
| Eidos | [采样后的决策](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1191-L1211) → [事务内收尾](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1625-L1673) | 待处理输入与协作变化可以推迟提交 |
| Codex | [run_turn 的采样结果](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/session/turn.rs#L591-L626) → [继续与压缩分支](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/session/turn.rs#L668-L750) | 结合模型跟进、队列与上下文压力决定下一步 |
| DeepSeek Harness | [turn 和 preStep](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/core/agent-loop/src/agent.ts#L323-L384) → [工具派发](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/core/agent-loop/src/agent.ts#L566-L597) | 在 Step 内提取调用，把额外上下文投到下一步，结合工具结论与外层回合判定 |

在 DeepSeek Harness 中，当前 Step 没有工具调用时可以返回 `completed`。再往外看，回合循环还会进行 `preStep`，检查是否出现了新的消息。读到局部的 `return completed` 就断言“这个系统不管追加输入”，会漏读外层协议。

在 Codex 中，`model_needs_follow_up || has_pending_input` 把模型意见和外部输入放在同一个继续条件中。Eidos 的教学价值在于最后还有一段可单独测试的数据库收尾条件。[后台结果测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_background_tasks.py#L322-L338)直接把一个本可结束的 Run 还原为有未交付结果的状态，验证提交受到阻止。

**可移植的测试**是把额外输入分别插在流结束前、流结束后但提交前、提交后。检查它有没有被遗漏或处理两遍。不要以三个系统恰好都出现了“完成”字样作为等价证据。

## 第三场，历史太长时，删什么最安全

- DeepSeek Harness 的 [selectCompactableRange](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction-basic/src/region.ts#L108-L158)先核对计量使用的节点与当前会话可见序列是否一致，从尾部累加要保留的 token，再向前移动切点，避免切开调用与结果。在[第 5 篇的实测](../evidence/cut.json)里，最低保留权重从 3 变成 4，实际保留量从 3 跳到 32。要规划最坏情况下的请求大小，单凭保留下限并不够。
- Codex 的[历史重组](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/compact.rs#L84-L115)重新构造前缀和环境信息，合并当前世界状态，再插回压缩后的历史。它强调恢复后的请求结构。
- Eidos 的[证据落地](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/summary_evidence.py#L63-L116)和[摘要检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/verified_compaction.py#L58-L131)还对来源、引文、未决副作用及待审批事实设置条件。它强调某项结论还能不能追溯。

三项可以一起做。把“工具调用与结果从中间被切断”“旧的工作目录被摘要带回”“文档里的测试示例被提升为执行证明”各写成一道独立的失败题。一个系统可以第一题做得很好，同时第三题仍有改进空间。

## 第四场，审批、插件和执行责任怎样拆分

**读 Codex 时，值得关注网络授权的范围。** [工具编排器](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/orchestrator.rs#L395-L453)保留受管网络拒绝的上下文，[后续路径](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/orchestrator.rs#L481-L552)区分最初批准来源和重试条件。Eidos 的 [ToolOrchestrator](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_orchestrator.py#L176-L238)明确排除网络拒绝进入一般无沙箱重试。这是容易说明的保守边界。如果需求是“只允许访问一个已审核的依赖源”，就要沿网络专用授权和实际出口约束继续检查，不能把一次联网批准自动解释为域名级隔离。

**读 DeepSeek Harness 时，可以重点看插件装配和收尾。** [策略流水线](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/core/tools/src/pipeline.ts#L191-L229)允许策略返回需询问的结果，允许后还要检查工具守卫。[派发与取消](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/core/tools/src/pipeline.ts#L298-L345)区分尚未开始和已进入工具主体的取消。[结果处理](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/core/tools/src/pipeline.ts#L548-L588)又对返回值做独立校验。它的 [Preset 装配](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/preset/agent-preset-registry/src/mount.ts#L203-L216)在挂载点审计服务边界。Eidos 的扩展启用、Step 绑定与执行意图已经有各自的记录，可以沿这条思路加强跨版本兼容测试，尤其是扩展更新与旧任务恢复同时发生时。

**Anthropic 的两个公开组件适合学习接口语义。** [Claude Agent SDK 的控制请求](https://github.com/anthropics/claude-agent-sdk-python/blob/a1ee24436e8d3e16ef8ae070d48df18142621372/src/claude_agent_sdk/_internal/query.py#L852-L880)调用[权限响应处理](https://github.com/anthropics/claude-agent-sdk-python/blob/a1ee24436e8d3e16ef8ae070d48df18142621372/src/claude_agent_sdk/_internal/permissions.py#L50-L109)。允许结果可以带更新后的参数或授权，拒绝结果可以带说明和中断要求。[Sandbox Runtime](https://github.com/anthropics/sandbox-runtime/blob/49abe53d05cc28c6de5cf9d556aa397598608ffd/src/sandbox/sandbox-manager.ts#L2587-L2605)刻意区别“未提供允许列表”和“显式空列表”。这两处都提醒我们，改写输入、调整授权、限制进程是不同的事。单凭这两份代码，无法判定 Claude Code 内部工具是否也有与 Eidos 相同的持久意图表。

## 第五场，历史记录和“谁说了算”

Codex 的 [rollout 记录器](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/rollout/src/recorder.rs#L1095-L1135)把持久化和刷写交给写任务，通过确认通道把结果回给调用者。它还提供[从状态数据库列出线程的入口](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/rollout/src/recorder.rs#L434-L472)。因此，用“Codex 只有文本日志”来和 Eidos 比较并不准确。

DeepSeek Harness 的 [Goal 折叠](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/goal/goal/src/fold.ts#L311-L348)按会话事件校验版本和轮次，恢复出持久目标视图。[激活标志](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/goal/goal/src/index.ts#L485-L504)由进程维护。Eidos 的 [Goal 结算](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L96-L143)直接关联业务表和 Run，重启时[显式暂停活跃目标](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L189-L196)。两边都给“历史上有一个目标”和“现在允许自主继续”划出了界线，保存方式不同。

事件重建擅长回答“这一状态是如何一步一步形成的”。关系表和事务查询容易表达“当前有哪些条件阻止成功”。这两种思路都需要对付历史数据迁移、写入失败和进程中断。选择时先列出最昂贵的故障，再决定用什么保存它。

## Eidos 的优势和代价，我会这样判断

| 场景 | Eidos 这版特别有价值的设计 | 仍需付出的代价或缺口 |
|---|---|---|
| 本地编辑后突然退出 | 工具、意图、尝试、Run 能分开检查，实验可以区分需要核对与可续答 | 未决状态还要交给具体工具核对，不能从本地记录推断远端结果 |
| 很长的排障会话 | 摘要引文可以回到来源，且能把不合格验证降级 | 来源合格不能保证验证命令覆盖了正确任务 |
| 多仓协作 | 有工作树交付、冲突保护、提交者证据归属和合并入口 | 共享根不自动获得相同隔离，跨仓集成仍需专门验收 |
| 自动工作与前台交错 | 等待批准、消息补充、自动触发有各自的身份与生命周期 | 用户仍需要理解哪些输入生效、哪些结果没有独立验证 |

这些是有适用条件的工程判断。若目标是写一条固定业务审批图，LangGraph 的显式节点更容易让业务开发者自行安排边界。若团队要把策略或工具执行器作为可替换插件，DeepSeek Harness 的装配与守卫分层值得细读。若目标是本机长时间修改代码，并在崩溃后解释发生了什么，Eidos 现有的工具级持久记录具有直接价值。真正的产品替代判断仍然要回到[配对评测](16-evaluation.md)。

---

[上一篇 16 · 评测器给了满分，为什么答案却是 142？](16-evaluation.md)　·　[专栏目录](../README.md)　·　[下一篇 18 · 如果只让 Eidos 再做三件事](18-roadmap.md)
