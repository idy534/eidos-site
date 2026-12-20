# 一次发送，为什么可能唤醒模型很多次？

你点下发送，界面很快出现一条记录。模型还没说话，文件也没动。此时系统已经承诺了什么？

最短的答案是，先看谁回了消息。桌面端拿到 Run 对象，表示一次工作已被接收。用户想知道的“任务完成了吗”，要等另一条路径给出回答。

![从桌面提交到排队、领取、采样和提交的控制流。工具结果回到下一次采样。](../figures/02-loop.svg)

## 追一遍真实入口

在 [useRunController](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/renderer/src/app/useRunController.ts#L190-L221) 里，渲染进程固定本次提交，刷新草稿，再调用 `window.eidosRuntime.startRun`。[preload](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/main/preload.ts#L460-L485) 把调用交给[主进程](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/main/main.ts#L2292-L2321)。主进程的 [RuntimeClient](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/main/runtime-client.ts#L543-L569) 给子进程准备管道，把 [run/start](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/main/runtime-client.ts#L1353-L1385) [序列化成 JSON-RPC 2.0 请求](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/main/runtime-client.ts#L1660-L1695)。这里讨论的是本地控制链。模型供应商连接是另一条链。

在 Python 端，[方法注册](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/protocol/server.py#L1639-L1647)把请求路由到 `RunApplication.start`。它会检查模型和输入引用，整理扩展信息，构造这次操作的比对材料。如果提供了 `operationId`，程序会尝试取回已经提交的操作结果。普通路径将 Run 排队，Goal 路径把目标和 Run 放在一起创建。[输入和重放判断](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/runs.py#L349-L446) · [入队与调度准备](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/runs.py#L553-L618)

这里有三个经常混用的标识。

| 标识 | 它回答的问题 | 不能拿它证明什么 |
|---|---|---|
| RPC `id` | 这条响应在答哪次请求 | 业务操作已经执行了几次 |
| `operationId` | 在同一操作范围和匹配的请求材料下，是否可以返回原结果 | 外部工具恰好执行一次 |
| `run_id` | 后续步骤、事件、结果属于哪条执行记录 | 这个目标只有一个 Run |

第一篇的实验会用相同请求提交两次，断言返回的 Run 相同，并且 `runs` 表只有一行。生产入口的请求材料还包括扩展快照等字段。遇到重用冲突，代码有专门的 [OPERATION_ID_REUSED 分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/runs.py#L588-L595)。只比较用户输入文本会把合法的“再做一遍”也误判成重复。

## 别让工作线程抢在回复之前

[Supervisor.prepare_next](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L281-L305) 调用 [claim_next_run_committed](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/runs.py#L450-L524)。SQL 先排除已请求取消、同会话有活跃 Run、团队调度条件不满足等情况，再按排队时间和创建序号选一项。它会创建或启动执行段，把 Run 从 `queued` 切到 `running`。

这里的“下一项”是满足条件的队列项，未必就是刚刚提交的那一项。Worker 还有一道启动门。[协议适配器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/protocol/server.py#L400-L417)在响应交付后通知 [RunStartOutcome](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/runs.py#L207-L235)。如果已经准备了 Worker，它会释放启动门。响应失败时，代码会尝试中止已准备的启动并处理中断。[Worker 代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L1031-L1127)最终调用 `engine.run`。

这个细节解释了为什么只看一列 `running` 看不出模型是否已经出网。调度器已经分配工作和模型请求已经发生，是两个观察点。

## 先把名词分清

沿着 [状态定义](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/state_machine.py#L7-L71) 和 [Step 表](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/schema.py#L329-L345) 往下读，可以把一次执行想成下面这棵树。示例中的数量是为了说明关系。

```text
Session  对话与工作区的归属
└─ Run  “读文件，再解释”
   └─ Segment  一段连续的执行
      ├─ Step 1  构建请求，模型提出 read_file
      │  ├─ Attempt 1  这个 Step 的第一次尝试
      │  └─ Tool call 1      执行读取并记下结果
      └─ Step 2  带回文件内容，模型给出答复
         └─ Attempt 1  下一个 Step 从第一次尝试开始
```

同一个 Session 可以有多个 Run。Run 等人回答后可以重新排队，产生后续执行段。Step 标识一次阶段性工作，工具批次可能包含多个调用。网络重试还会留下请求尝试记录。看到日志里有三次模型请求，不能直接推断用户发了三次消息，也不能推断工具执行了三次。[请求尝试表](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/schema.py#L361-L393) · [澄清后重新入队测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_planning.py#L115-L150)

## 把一次真实循环摊开看

上面的树是示意。下面这张表来自一条实际运行记录。我给空目录布置的任务是“检查 receipt.txt，若不存在就写入一行 once，再读取”。脚本模型按顺序提出读、写、读，再输出一句话。Eidos 负责真正分发工具和保存结果。本实验直接创建 Run，不经过桌面调度，审批回调只为这个固定动作提供同意。

| Step | 请求里已有几个工具结果 | 本次提议 | 工具调用状态 | 实际结果 | 意图记录 |
|---|---:|---|---|---|---|
| 1 | 0 | 读文件 | completed | file_unavailable | 无 |
| 2 | 1 | 应用补丁 | completed | ok | completed |
| 3 | 2 | 再读文件 | completed | ok | 无 |
| 4 | 3 | 回答文字 | 无调用 | Run 成功 | 无 |

[采集程序](../labs/trace_probe.py) · [按顺序保存的观察记录](../evidence/trace.json)

第一行很容易看错。调用状态是 `completed`，因为读取动作已有明确的返回结果。其结果里的 `outcome` 却是 `error`，错误码是 `file_unavailable`。第二次请求携带了这份观察。写入之后的再一次读取使用相同路径，这次才成功。最后的文件字节是 `111 110 99 101 10`，即 `once` 和一个换行。

我用了两种互相补充的观察。脚本模型[保存它收到的上下文](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/client.py#L259-L283)，用于统计每步请求实际看到了什么。引擎在[采样前后](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L882-L899)和[工具批次前后](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1286-L1296)发出跟踪点，脚本再从数据库回读 Step、模型尝试、工具结果和意图。最终记录为一个 Segment、四个 Step、每步一次模型尝试、三条调用和一条写入意图。

如果只数 `tool_calls.status=completed`，这里会得到三次“完成”。若指标定义为工具返回业务成功，只有两次。再问任务是否完成，需要另查磁盘和目标。这个小例子可以直接拿来校准自己的监控指标。也要记得，脚本预先安排了第二步写入，实验能证明错误结果被送回模型，不能证明在线模型一定会据此选对下一步。

## 一个回合究竟怎样结束

假设模型说“我来检查”，同时发出读取工具调用。如果 UI 看到文字就标记成功，它甚至还没拿到文件内容。Eidos [在采样后合并待处理输入](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1191-L1211)，再交给 [LoopDecisionEngine](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/decision.py#L21-L76)。这个函数在多个边界被调用，以下是它收到相应参数时的优先次序。

1. 已取消时优先取消。有收敛保护信号时先交给暂停处理。上下文不合预算时要求压缩。
2. 工具批次可执行或已经完成时继续处理。模型给出进度文字也不会使这一批工具消失。
3. 没有工具但还有用户输入，或仍需模型跟进时，再走一轮。
4. 没有工具，有可提交的助手条目，且无需跟进时，才产生 `COMPLETE` 候选。空响应和错误协议还有单独的有限修复逻辑。

这里的 `PAUSE` 是循环内部的动作。它和用户能看到的 Run 状态属于不同枚举。[工具批次完成后的调用点](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1378-L1412)有时会退避、带着反馈重建上下文。不能见到 `PAUSE` 就说“任务已停，必须由用户恢复”。

[状态转移表](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/state_machine.py#L125-L146)还有个容易画错的地方。正常完成允许 `running → succeeded`。`finalizing` 的出口列有 `stopped`、`failed`、`canceled`、`interrupted`。把所有成功路径都画成“先 finalizing 再 succeeded”会误导排障的人。

## 最后一行回答与最后一次检查之间

假设模型已经返回“检查通过”。就在数据库准备提交时，后台测试结束，留下一个失败结果。旧答复里不可能有这条信息。

[complete_assistant_and_run_committed](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1625-L1706) 在写入前重新检查取消、待处理输入、活跃子任务、未交付的后台结果和团队消息。在提供协作基线时，它还比较协作状态。发现变化就抛出 `RunCompletionDeferred`。[调用方](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1531-L1566)区分取消与延迟完成，必要时保留这条助手消息，继续处理新事实。

这就是把最后一次检查放进提交路径的价值。循环在上一时刻做出的正确判断，下一时刻也可能过期。另一个独立写入者有机会在两次检查之间改变事实。数据库事务能保护库内的这组记录，外部文件变化仍需另外核对。

## 反复读同一个文件，算死循环吗？

第一次读到 `24`，用户把它改成 `42`，第二次读取完全合理。连续两次请求参数相同，本身没有给出答案。

Eidos 的 [LoopGuard](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/loop_guard.py#L80-L101) 把调用和工作区版本、待核对状态的代次、上下文事实及活动错误一起考虑。[进展判断](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/loop_guard.py#L129-L176)还关心新结果、新事实、新输入。对可识别的活动进程轮询，代码保留原有判断依据，不把每次等待都算作新进度。[重复路径的处理](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1227-L1276)可以跳过重复工作，反馈给下一次采样。

Codex 也在 [run_turn](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/session/turn.rs#L591-L626) 把模型的跟进要求和队列中的输入做逻辑或，并在工具与采样结束后处理异步 Hook 结果。两者都把“继续”的判断放到了模型答复之外。Eidos 额外值得学习的地方，是在这里展示的 SQL 提交路径还能解释为什么推迟完成。仅凭这段对照，无法判断哪个产品漏消息更少。

**读者练习。** 在纸上排三个时刻，模型返回、用户追加、提交成功。让后两个交换次序。先追加时，应在本轮继续处理。先提交时，新增输入需要有新的归属。可从[最终采样期间的新输入测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_runtime_context.py#L1246-L1285)开始查。真正值得断言的是输入被处理一次并有记录，而非界面中出现了几段文字。

---

[上一篇 01 · 模型说完成了，文件在哪里？](01-what-finished.md)　·　[专栏目录](../README.md)　·　[下一篇 03 · 流断在半句话，下一次要重试什么？](03-model.md)
