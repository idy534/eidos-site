# 工具调用从一个名字变成一次真实动作

模型发来 `apply_patch`。如果你能回答下面三个问题，就已经掌握了工具系统最重要的部分。它看见的是哪个版本的工具？谁批准了哪一次操作？进程突然退出后，凭什么知道应该接着做什么？

![只读和副作用路径共用入口与结果提交，副作用路径还要保留授权和持久意图。](../figures/06-tools.svg)

## 一张声明要给三类读者看

[ToolSpec](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L49-L81) 包含名字、描述、输入形式、结果约束、可见性、副作用类别、审批、超时、批次和投影策略。旁边的 [ToolProvenance 与执行策略](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L98-L141)还保存来源和执行条件。三类读者从中取不同的信息。

- 模型需要知道用途、参数和何时调用。
- 调度器需要知道能否并行、是否占用独占资源、何时取消。
- 恢复程序和审查者需要知道当时绑定的工具、来源和结果。

如果你在写一个“查询订单”工具，名字只能说明意图。后端如果顺手把订单标记为“已读”，它就会改变业务状态。在接入前应让服务负责人说明这一点，将它纳入授权和故障测试。不能根据动词自动决定读写属性。

## 可发现、可调用、获准执行，各有一个判定点

假设接入了 17 个符合延迟加载条件的小型 MCP 工具。[候选计算](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/search.py#L31-L51)先排除常驻工具和无法单独激活的过大定义。如果余下候选总量超过预算，会把整组候选延后展示。在这版实现里，[边界值](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L43-L51)为 16 个、定义合计 128 KiB，单个参与激活的定义不超过 32 KiB。[预算函数](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L868-L879)

这解释了两个看似相反的现象。第 17 个候选接入后，模型初始看到的同类工具可能突然变少。一个单独就超过激活上限的定义，反而可能继续直接展示，否则用户能搜到却永远不能激活它。[对应的边界测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_tool_search.py#L92-L158)覆盖了数量、大小、常驻和激活。

`tool_search` 命中后，要等新 Step 绑定工具集。[StepToolSnapshot](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L604-L643)区分可用和延后名称。[执行控制器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L609-L648)遇到尚未激活的调用会给出 `tool_not_activated` 等反馈。能看见工具之后，仍要验证参数和实际权限。

> 这里的 16 限定的是延迟激活集合。它既不能用来统计系统支持的工具总数，也不能充当“最多允许执行 16 个工具”的安全策略。

## 把一次写入拆成六个问题

处理有副作用的动作时，可以按下面的顺序读。表中是职责分解。实际实现分散在控制器、具体工具处理器和仓储方法里。

| 阶段 | 要得到什么答案 | 失败后应该看到什么 |
|---|---|---|
| Validate 校验 | 这一步有该工具吗，载荷是否合法 | 给出可修正的问题，不进入真实写入 |
| Permission 授权 | 对这个目标、这次操作，策略和用户是否允许 | 拒绝、请求批准，或等待条件满足 |
| Durable Intent 持久意图 | 数据库已经记下要做的动作与前提吗 | 记录失败就不启动动作 |
| Execute 执行 | 实际动作是否已开始，产生了哪些观察 | 记录已知失败，区分结果未知 |
| Verify 核对 | 结果结构和工具自身的后置条件成立吗 | 无法确认的影响需要另行核对 |
| Commit 提交 | 工具、条目、展示结果和事件能否一致保存 | 避免发布一个没有持久记录支撑的成功 |

`read_file` 这样的读取不需要制造一条假写入意图。Eidos 状态工具、工作区修改、Shell 和外部工具也有各自的执行路径。[注册表里的运行时分型](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L228-L284)说明了为什么不能用一段装饰器推断所有工具都发起同一种人工审批。

### 选一条具体路径看

1. [参数校验](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/registry.py#L395-L465)和[调用检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L628-L675)把不合法的请求留在执行器外。对补丁，解析器还可能报告具体行的问题。[格式错误测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_file_write_approval.py#L69-L89)
2. [FileChangeToolHandler](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L378-L449)准备目标路径和写入范围。随后根据已有权限、外部路径、沙箱可用性和模式，[选择既有授权或额外批准的路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L451-L541)。
3. [工作区写入授权](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L408-L436)会记录意图，再询问存储层这个动作是否已获得授权。其中确实有 `approval_required=False`。这条路径可能已由工作区权限覆盖，不能据这个参数判断所有写入都跳过授权。需要额外批准的分支另走[通用副作用授权](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L463-L501)。
4. [真正执行](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L389-L406)前先标记动作开始，再调用执行函数，根据具体路径核对结果。控制器随后还会[校验结果并生成投影](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L930-L969)。
5. [提交调用](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L988-L1025)会分别传入原始结果、模型结果和界面结果，以及工作区变化、时长等信息。只看界面上的一句摘要，可能漏掉原始错误和需要核对的影响。

“Verify”在这里有一个明确范围。`declare_outputs` 能认真核对文件元数据，仍然无法断言文件中的算术答案正确。工具层验证自己负责的事情，任务层另设验收。

## 一批四个调用可以开四条线程吗

假设模型依次提出 `读 A、读 B、改 A、再读 A`。最后一次读取需要看到修改后的状态。如果按名称把所有读取抽出来先做，程序就悄悄改变了模型请求的语义。

[ToolCallRuntime](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L2368-L2406)在具备异步内核等条件时寻找连续且允许并行的读取段。[资格判定](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_dispatcher.py#L360-L375)包含工具可用性、函数载荷、批次策略和并发策略等。参数安全性还要另查。于是这个例子可以排成下面的顺序。

```text
时间向右 →      第一组               边界            下一组
              ┌─ 读 A ─┐
              └─ 读 B ─┴──────→    改 A    ──────→  再读 A
```

[ToolConcurrencyGate](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L145-L184)还检查独占、资源键冲突、并发上限和等待期间的取消。它的作用范围在 Run 内。两个独立 Run、另一位开发者或编辑器同时修改文件，仍需要文件版本检查或隔离工作区。

Codex 在 [并发派发](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/parallel.rs#L136-L155)中向路由器询问并行能力，再[取得异步读锁或写锁](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/parallel.rs#L216-L236)。读锁可以让获准并行的调用重叠，写锁独占。这是另一种表达互斥的方式。两套设计都依赖工具元数据正确。只比较锁的类型，推不出吞吐量。

## 写一个能抓到真错误的测试

[Eidos 的三个契约测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5c_tool_state_machine.py#L232-L272)分别让用户拒绝、让写意图失败、观察控制器是否回查数据库。前两项断言的是副作用处理函数根本没有被调用。这比检查错误字符串更强。一个“先写了文件，随后返回拒绝”的实现，也能通过只看字符串的测试。

**练习。** 为“导出报表”写三条测试。参数不合法时，目录里没有新文件。批准后意图写入失败，导出函数调用数为零。文件已写而结果提交失败，系统告诉用户仍需核对。最后一条可以直接照[第 9 篇的真实故障点](09-recovery.md)来做。

---

[上一篇 05 · 同样一句「17 passed」，为什么有的不能写进摘要？](05-memory.md)　·　[专栏目录](../README.md)　·　[下一篇 07 · 点了同意，进程究竟能做什么？](07-permissions.md)
