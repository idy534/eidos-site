# 文件写完，进程消失了。重启后敢再写一次吗？

这是整套专栏里最值得动手的一篇。我们让真正的 Eidos 文件工具写一行 `once`，选几个位置让子进程突然退出。然后关闭实验者的“上帝视角”，只看恢复程序当时能看到的数据库记录，猜一猜文件在不在。

![实验时间轴。意图提交后至结果提交前，磁盘可能有两种状态，而恢复程序拿到相同的未决证据。](../figures/09-crash.svg)

## 先写出最危险的三行

```python
record_intent(action)        # SQLite 事务 A
perform_external_action()    # 写文件、远端操作等
record_result(result)        # SQLite 事务 B
```

这段教学伪代码中间的一行，是整个问题的来源。即使两个本地事务各自都能完整提交，外部调用也没有跟着 SQLite 一起提交。把第二行包在一个很长的本地事务里不会让文件系统突然获得回滚能力，还会延长其他写入者的等待时间。

假设工作区里没有 `receipt.txt`，模型只提出一次新增文件的补丁。我们在动作之前保存“准备写”，在动作之后保存“知道写入结果”。两次保存之间，就是**结果不确定的时间窗口**。

## 实验怎样做

[crash_probe.py](../labs/crash_probe.py) 让父进程为每组创建临时工作区，启动独立 Python 子进程。脚本模型只会提出固定补丁和一句答复。遇到审批回调，夹具对这条受控请求返回同意。实验没有连接模型服务，也没有把已有项目目录交给文件工具。

子进程在指定点用 `os._exit` 退出，跳过正常清理。父进程只接受约定的退出码，超时或在错误位置崩溃都视为实验失败。父进程先读文件，然后用新的 `SessionStore` 打开同一份状态，再读文件和表记录。这个顺序允许我们独立对照磁盘变化与恢复结果。

| 切点 | 怎样截断 | 为什么选这里 |
|---|---|---|
| `tool_block` | 使用[控制器已有故障点](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L650-L674) | 调用已建档，工具运行时还未被调用 |
| `after_intent` | 在测试子进程内包一层真实的 `begin_durable_intent`，等它返回后立即退出 | 意图已提交，实际文件动作还未开始 |
| `tool_late_result` | 运行时返回、控制器观察结果之后的[故障点](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L663-L679) | 文件已产生，控制器还没有提交最终工具结果 |
| `next_sample` | 在脚本模型的下次请求入口退出 | 工具结果已提交，最终回答还没产生 |
| `normal` | 不注入故障 | 核对正常写入与收尾 |

这里的 `after_intent` 和 `next_sample` 是实验自己起的名字。另两个是项目中已经存在的故障点。[注入机制](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/fault_injection.py#L8-L36)只在子进程作用域内使用。这个实验模拟进程退出，不涵盖机器断电、磁盘写缓存丢失或数据库文件损坏。

## 看结果，先遮住第二列

下面的文件内容均在重开前后各读取一次，五组前后一致。`once` 后面实际有一个换行。待核对一列直接读 `runs.reconciliation_required`。

| 切点 | 恢复前的文件 | 意图状态 | 恢复后 Run | 待核对 |
|---|---|---|---|---|
| 工具调用前 | 不存在 | 没有记录 | `interrupted` | 否 |
| 意图提交后 | 不存在 | `interrupted` | `interrupted` | 是 |
| 文件写入后 | `once` | `interrupted` | `interrupted` | 是 |
| 下一次采样 | `once` | `completed` | `queued` | 否 |
| 正常对照 | `once` | `completed` | `succeeded` | 否 |

[五组原始记录](../evidence/crash.json) · [运行说明](../LABS.md)

第二、三行的 Run 状态、意图状态和两个风险标志完全相同。拿掉文件这一列，你没有足够依据区分两行。任何只凭这组状态决定“重新写一次”的算法，在其中一行都会重复尝试已经发生的动作。反过来，如果一律告诉用户“已经写成功”，又会在另一行给出错误答复。

这也是持久意图容易被误解的地方。**意图证明系统准备执行过某个操作。它让未知变得可识别，但不能把未知变成成功。**

### 为什么第四行可以继续

恢复程序在[选取可重新排队的 Run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L145-L178)时，检查取消请求、未决审批、未结束或不确定的意图及尝试、仍在运行的工具和收尾尝试。已经通过第一轮筛选的 Run 还要经过[模型重试预算和期限判断](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L354-L389)。并非任何模型阶段的中断都可以重新排队。

实验第四行符合条件。父进程主动领取原 Run，再给引擎一个只会回答文字的脚本模型。它收到的首份上下文已经包含 `apply_patch` 的工具结果。最后 Run 变成 `succeeded`，数据库中只有一条工具调用，文件仍是一行。恢复程序交还给模型的是已有结果。这比只看“任务还能继续”多验证了一步。

第一行也值得注意。动作尚未开始，却已有正在处理的工具记录。普通模型请求的重排队筛选会排除它，所以结果是中断且没有待核对标记。判断能否继续和判断是否有未决影响，是两个不同的问题。

## 源码里怎样保住这条线

[begin_durable_intent](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L2423-L2488)要求条目和工具调用处于合适状态，并按请求决定是否需要关联已批准的记录。数据库保存调用归属、执行前提等信息。[side_effect_authorized](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L2490-L2509)查询仍在进行的条目、工具和意图，控制器在真正执行前据此检查。

[保存工具结果](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1989-L2017)时，普通已知结果可让意图结束，需要核对时标为 `uncertain`，仍在受管运行的 Shell 则可保持 `running`。不同表的枚举不能混用。此次文件故障实验里看到的是恢复后意图 `interrupted`。另一条[工具尝试恢复测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_execution_attempt_persistence.py#L85-L125)观察的是 `tool_attempts.status=uncertain`。

[重启处理](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L229-L306)识别遗留意图和尝试，再[递增核对代次、标记 Run 并追加事件](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L307-L352)。它还有单独的[等待输入和等待审批恢复条件](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L179-L228)。因此，不宜把整个恢复过程概括成“所有运行中的任务重启后一律失败”。

## 真正接入外部系统时，我会怎么做

以下是设计建议。不同工具需要不同的核对依据。表里的协议需要外部服务配合，Eidos 没有凭本地 SQLite 自动获得这些能力。

| 动作 | 恢复后先查什么 | 哪个问题仍需保留 |
|---|---|---|
| 用确定内容替换文件 | 原版本、预期内容、当前版本、是否有人继续编辑 | 内容吻合能说明当前状态，未必能证明是谁写的 |
| 追加一条记录 | 记录是否有可查询的业务编号、目标中是否已有对应记录 | 单看最后一行，无法排除相同内容由别人写入 |
| 提交远端作业 | 远端任务编号、请求去重能力、作业状态 | 连接断开不能证明远端未接收 |
| 发送通知 | 发送服务的回执或投递查询 | 已受理、已送达、对方已读是不同事实 |

如果服务允许用稳定的业务操作号去重并查询，就让同一逻辑动作沿用那个编号。若服务没有可靠查询能力，就把未知状态展示出来，列清楚最后一次已知事实，请人决定下一步。多发一次通知和重复执行一次迁移的成本不同，不应套用同一重试策略。

[本地 SSH 断线测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_remote_connections.py#L464-L497)从另一个角度验证这一点。测试服务在动作发生后断开，重启后检查派发次数，避免自动再做一次。这并不证明世界上每个远端服务都能提供可靠对账。

**挑战题。** 如果你只保留一列 `success=false`，上面五行里有哪些必须执行不同后续动作的情况会被合到一起？至少有三种。第一行可以重新规划，第二、三行要先核对，第四行应继续生成回答。一个布尔值表达不了这张决策表。

---

[上一篇 08 · 命令返回了，文件为什么还在变？](08-shell.md)　·　[专栏目录](../README.md)　·　[下一篇 10 · 一次提交，两次通知。到底重复了什么？](10-events.md)
