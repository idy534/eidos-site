# 术语与源码导航

遇到一个陌生实现，先不用背模块目录。给系统一个很小的任务，例如“只读一次文件，把内容告诉我”。找出请求如何进入、模型真正收到什么、工具何时被允许执行、答案在哪里最终提交。接着换一条会修改文件的任务，比较多出来的记录。这个顺序可以迁移到大多数 Agent 源码阅读工作中。

## 随手查术语

| 术语 | 本专栏中的意思 | 从这里开始读 |
|---|---|---|
| Harness | 组织模型、工具、状态、环境、反馈与验收的运行机制 | [01 · 最小循环](chapters/01-what-finished.md) |
| Session / Run | 会话承载上下文和环境，一次 Run 承载一次可追踪的执行 | [02 · 层级关系](chapters/02-loop.md) |
| Segment / Step / Attempt | 一段连续执行、一个步骤、一次具体尝试。模型和工具各自有尝试边界 | [03 · 重试单位](chapters/03-model.md) |
| Projection 投影 | 从完整事实中选出一个消费者需要的表示，例如模型可见文本与界面摘要 | [06 · 工具结果](chapters/06-tools.md) |
| Context 上下文 | 本次模型请求实际能够使用的材料 | [04 · 预算与来源](chapters/04-context.md) |
| Compaction 压缩 | 在上下文有限时，保留仍需使用的事实与近期材料，并缩短较早历史的表示 | [05 · 证据等级](chapters/05-memory.md) |
| Permission / Approval | 策略规定当前范围，审批对具体请求作出决定 | [07 · 权限](chapters/07-permissions.md) |
| Sandbox 沙箱 | 在执行时约束进程可访问资源的机制 | [07 · 平台差异](chapters/07-permissions.md) |
| PTY 伪终端 | 让程序按连接终端的方式处理输入、控制和输出 | [08 · 进程与输出](chapters/08-shell.md) |
| Durable Intent 持久意图 | 在副作用开始前留下可恢复的执行前提与归属 | [09 · 中断切点](chapters/09-recovery.md) |
| Reconciliation 核对 | 依据额外观察确认外部动作的真实结果，或保留未知 | [09 · 外部动作](chapters/09-recovery.md) |
| Idempotency 幂等 | 同一逻辑请求重复到达时，避免产生额外的业务效果。需要先定义请求身份 | [10 · 投递窗口](chapters/10-events.md) |
| Outbox 事务发件箱 | 与业务变化一起保存、等待后续处理的通知记录 | [10 · 两次通知](chapters/10-events.md) |
| Checkpoint / Rewind | 在本文的 Eidos 文件场景中，保存并恢复作用范围内的 Git 状态。图框架的检查点另有含义 | [11 · 文件](chapters/11-workspace.md) · [17 · 图状态](chapters/17-comparison.md) |
| Fork / Worktree | 前者可以分出独立历史，后者提供另一份 Git 文件环境 | [11 · 两种时间点](chapters/11-workspace.md) |
| Goal / Plan | 持续目标与可修订、可确认的实施方案 | [12 · 授权与续跑](chapters/12-goals.md) |
| Skill / MCP / Hook / Plugin | 分别处理技能材料、外部能力协议、生命周期回调与扩展包 | [13 · 接入](chapters/13-extensions.md) |
| Agent / Team | 单个执行者和带任务、依赖、审查、交付关系的协作机制 | [14 · 团队](chapters/14-agents.md) |
| Trace / Span | 一次运行的追踪关系与其中单段工作记录 | [16 · 失败归因](chapters/16-evaluation.md) |
| Grader / Oracle | 前者执行判分逻辑，后者提供用于判定的预期或独立真值 | [16 · 反例](chapters/16-evaluation.md) |

## 六个可从头跟读的调用链

下面每行按阅读顺序排列，省略了适配和错误处理层。源码页面从相应的关键分支开始。查找自己关心的变体时，先看入口有没有真的传入你关心的参数。

| 问题 | 起点 | 中间决策 | 落到哪里 |
|---|---|---|---|
| 用户点击发送 | [渲染进程提交](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/renderer/src/app/useRunController.ts#L190-L221) | [Python 注册入口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/protocol/server.py#L1639-L1647) · [请求与入队](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/runs.py#L553-L618) | [领取并开始一个执行段](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/runs.py#L450-L524) |
| 哪些材料会发给模型 | [目录规则](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L600-L621) | [压低上下文占用](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/builder.py#L753-L774) · [生成请求快照](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/plan.py#L148-L196) | [核对尝试并采样](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/sampling.py#L165-L193) |
| 工具到底有没有写入 | [校验与分发](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L609-L675) | [权限分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L451-L541) · [持久意图](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L2423-L2509) | [核对](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L389-L406) · [提交结果](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1989-L2017) |
| 重启后哪些事情可以继续 | [筛出模型请求](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L145-L178) | [不确定的工具与动作](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L229-L306) | [标记核对或重新排队](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L307-L389) |
| 用户新输入会不会被丢掉 | [模型回答后的决策](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1191-L1211) | [提交前再次检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1625-L1673) | [处理被推迟的完成](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1531-L1566) |
| 为什么显示完成 | [模型提交的证据](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/goal.py#L22-L35) | [保存候选](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L355-L375) | [Goal 结算](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L96-L143) · [CLI 结果](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_cli/exec_command.py#L410-L459) |

## 对照项目和证据等级

| 固定源码 | 主要用途 | 本次怎样核对 |
|---|---|---|
| [Eidos](https://github.com/idy534/Eidos/tree/bfe5ceb289be3c393384263a6589848a4d6bf228) | 整套主线 | 固定提交、定向测试和本地故障注入 |
| [OpenAI Codex](https://github.com/openai/codex/tree/970111f6cb62cc02fe36a82ea7d71b37a2889c97) | 回合循环、网络与授权、并发、压缩和历史 | 本地检出源码，未运行客户端 |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness/tree/4b399c39a6d1479cd84ca591b4d7c88e24d38a96) | 插件、执行策略、上下文切点、目标事件 | 本地读取固定版本并运行选区与配对函数，未启动客户端 |
| [LangGraph](https://github.com/langchain-ai/langgraph/tree/a17c5dc0f228aeec0306ff935080b1a8479b1ea2) | 图检查点、人工中断和恢复粒度 | 固定源码与实际依赖比对、六组节点计数实验 |
| [Claude Agent SDK Python](https://github.com/anthropics/claude-agent-sdk-python/tree/a1ee24436e8d3e16ef8ae070d48df18142621372) | 宿主权限回调与控制请求 | 逐行阅读公开组件，不外推产品内部 |
| [Anthropic Sandbox Runtime](https://github.com/anthropics/sandbox-runtime/tree/49abe53d05cc28c6de5cf9d556aa397598608ffd) | 网络配置语义、平台策略装配 | 逐行阅读公开组件，未运行沙箱 |

[逐条定位表](evidence/sources.csv)按篇目记录链接。同一行代码可能被几篇文章从不同角度引用。统计链接数量只能说明定位覆盖，不能把它当作独立证据条数。

## 一个评审例子

看到“恢复前会验证 MCP 配置”时，先搜[验证器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/long_task.py#L367-L444)有没有对应参数，再看[真正的调用方](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L497-L522)有没有采集并传入。最后查[直接调用验证器的测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_long_task_lifecycle.py#L98-L129)和实际入口的差异。完成这三步，才能判断你看到的是类型能力、局部行为还是生产调用链上的保证。

把同样的方法用于“有文件”“测试已通过”“用户已经批准”“消息已经送达”。这些词看起来是结果，每一个都应该能还原成具体的观察、适用范围和失效条件。

[返回专栏目录](README.md) · [进入实验手册](LABS.md)
