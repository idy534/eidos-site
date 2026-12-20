# 计划可以改，目标可以续。谁有权宣布结束？

“把退款接口迁到新字段，兼容旧客户端，跑通回归。”这句话里有一个目标、几个验收条件，以及很可能尚未确认的实施计划。若模型写出三个待办并逐个打钩，这个任务完成了吗？

在 Eidos 源码里，我会分别找四份记录。计划说明用户确认了哪一版方案。待办帮助模型记住进度。Goal 表示是否还有持续推进的目标。Run 表示这一次执行怎样结束。把它们放进同一个“完成百分比”，会丢掉最有用的信息。

![计划版本、目标续跑、单次执行和独立验收各有不同的判断条件。](../figures/12-goal.svg)

## 先处理人的输入

**澄清问题**是在补任务定义。例如旧字段需要保留到什么时候。**操作审批**是在批准权限。例如是否允许改另一个仓库。即使用户回答了第一问，也不能推导第二问已经获准。

[PlanningRepository.ask 和 answer](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/planning.py#L269-L321)把问题和对应 Run、工具条目联系起来。需要挂起时进入等待，回答满足条件后再排队。[测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_planning.py#L115-L150)核对的是原 Run 恢复，避免用户回答一次却创建了两次独立执行。

计划确认又有不同语义。[bind_run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/planning.py#L75-L90)检查计划归属、修订号、待审状态及是否已经关联执行 Run。执行时将计划标为接受并绑定 Run。试想用户打开第 4 版准备确认，另一窗口刚保存了第 5 版。如果只传计划标识，执行器就可能拿到用户从未批准的第 5 版。[计划版本与重复确认测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_planning.py#L77-L112)给出了防止这种混淆的约束。

待办更轻。[压缩时的待办转换](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/compactor.py#L346-L352)会把它标成模型声明、尚未验证的后续步骤。把待办当作提醒很有用，把勾选当作测试通过就越过了证据边界。

## 一个目标为什么会有好几个 Run

[GoalSample](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/goal.py#L37-L71)保存目标标识、目标内容的修订和本次激活代次。可以把它读成一个问题，“你现在提交的判断，针对的还是刚才读到的那件事吗？”

举一个时间顺序。第一次激活时模型准备移除旧字段。用户途中追加“再保留一个版本”。[输入处理](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L313-L342)会使旧的完成候选失效，更新激活信息并处理旧续跑意图。旧请求稍后说“我已经移除了”，不能按原先的条件结算新任务。

当一次 Run 正常结束，目标仍待推进时，仓储可以保存后续执行的意图。[选择和接受续跑](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L377-L404)会再看目标是否活跃、修订与激活代次是否仍匹配、会话是否已有工作。[用户排队优先测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_goals.py#L162-L167)表明，后续意图可以保留，同时让新输入先走。

目标也需要刹车。[进展计算](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L144-L155)从已完成且成功的工具结果中寻找新的进展记录，排除 `update_goal`、`automation`。已知记录只保留有限集合。它比“又过了一轮”更有信息量，却仍然只是进展代理。一直读取不同文件可以提供新信息，未必让退款兼容性变得更好。

[周期保护设置](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/guardrails.py#L12-L19)默认连续空转上限是 3。token 和 Credits 上限可以配置，默认没有设置。[结算分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L156-L186)汇总这一激活下相应 Run 和子会话的模型尝试用量，达到配置条件时可暂停目标。这条路径在 Run 结算时作决定，不能把它解释成每产生一个 token 就硬性截断。[三次无进展测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_goals.py#L180-L187)

## 暂停是一项协作协议

如果人在写文件正中间按下暂停，立即冻结任意一行代码，可能把未释放的资源也冻住。Eidos 在[模型调用前后](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L882-L894)、[工具批次前](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1283-L1296)和[批次后](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1338-L1349)设置暂停安全点，由 [_pause_at](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1737-L1775)处理长任务状态。安全点是可以协调暂停的位置，和上一篇用来回退文件的 Git 检查点不是一回事。

[Supervisor.resume_run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L469-L495)先记录恢复请求，再采集并核对条件。结果不适合继续时，会撤回这次恢复请求。重启期间还有专门的验证入口。另一方面，[recover_goals](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L189-L196)会把活跃目标暂停、清理候选，避免进程重新启动就把自动续跑当成普通排队工作。

### 只看校验器签名，很容易高估保障

把 [ResumeVerifier.verify](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/long_task.py#L367-L444) 和 [Supervisor 的实参](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L497-L522)并排看，才能下结论。

| 事实 | 这里实际做了什么 | 结论边界 |
|---|---|---|
| 目录身份、Git HEAD | [重新观察目录和有基线的 HEAD](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L524-L554) | HEAD 不变不能证明所有未提交文件都不变 |
| 规则、索引、上下文计划 | [查询最近计划，按条件重新解析规则](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L560-L606) | 索引比较不等于重新扫描整个仓库 |
| 权限快照、待审批 | 调用者传入对应观察值 | 对本次观察范围有效 |
| 模型、凭据、Seatbelt、MCP 配置、检查点完整性 | 校验器有入参和分支，所引调用点没有逐项传值 | 此处依赖默认值。其他阶段可能另行拒绝，不能据此宣称恢复前逐项实测 |
| 未完成意图 | [类型化结果测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_long_task_lifecycle.py#L98-L129)里，单独设置 `durable_intent_unfinished=True` 仍可得到 `SAFE_RESUME` | 这个判定器不独立证明副作用已安全。重启另查[数据库恢复逻辑](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L145-L178) |

它提示了一个可执行的改进。把已观察、无需检查、确实不可用和没有观察到分开表示。每一项依赖都从真正的恢复入口测试，不能只构造一个参数直接调用校验器。

## 回到两字节实验

下面是[原始记录](../evidence/goal.json)的完整解释。所有 Run 都是 `succeeded`，但它们对应了不同的事实。

| 模型顺序 | 文件 | 关键工具结果 | Goal | 字节验收 |
|---|---|---|---|---|
| 只声明 | `42` | 声明已记录 | complete | 通过 |
| 只声明 | `24` | 声明已记录 | complete | 失败 |
| 只声明 | 无 | 声明已记录 | complete | 失败 |
| 先登记再声明 | `42` | 登记成功 | complete | 通过 |
| 先登记再声明 | `24` | 登记成功 | complete | 失败 |
| 先登记再声明 | 无 | 登记失败，声明仍记录 | complete | 失败 |
| 先声明再读取 | `42` | 更晚的读取成功 | active | 通过 |
| 声明时证据为空 | `42` | 拒绝空证据 | active | 通过 |

`update_goal` 返回 `goal_declaration_recorded` 时，写进去的是候选。最终提交还要经过[版本、终态与后续调用检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L96-L143)。这解释了最后两行，也解释了为什么“先登记失败，再错误声明”值得单独作为回归用例。检查候选是否过期与检查候选内容是否可信，是两项独立工作。

## 我会怎样改完成协议

下表是一个接口设计建议，字段名仅供教学使用。它保留现有执行状态，新增独立验收的表示，不把纯分析任务误判成“没有文件所以失败”。

| 需求 | 可以接受的证据 | 需要重新检查的情况 |
|---|---|---|
| 文件 `answer.txt` 内容为 `42` | 当前工作区身份、目标相对路径、实际字节比较结果和版本 | 文件被替换，或者验收后又改写 |
| 旧客户端仍能访问 | 测试目标、用例集合、退出状态、提交时适用的输入版本 | 没有收集到用例、范围不对、代码又变了 |
| 解释方案并引用依据 | 可定位的引用、可复核推导、明确注明未知 | 引用不支持结论，或需要人作主观判断 |
| 远端操作已完成 | 对应目标和操作号的远端查询或回执 | 只有连接断开的本地记录 |

我会让每条要求有 `通过、失败、尚未验证、需人工判断` 四种候选结论，另记影响是否已经核对。执行结束可以和验收失败并存。若发生未知的外部变更，就保留未决事项，不把再次发送动作当作通用的验证方法。

DeepSeek Harness 在 [goal 事件折叠](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/goal/goal/src/fold.ts#L311-L348)中根据会话事件验证目标、版本和后续轮次，且[进程内激活状态从 disarmed 开始](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/goal/goal/src/index.ts#L485-L504)。Codex 在 [Goal 工具](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/ext/goal/src/tool.rs#L248-L310)区分模型可请求的状态与受系统管理的用量状态。三种实现都提醒我们把“能否再推进一轮”和“用户目标是否已经兑现”分别设计。不能凭这两段源码认定外部产品一定会拒绝第一篇的错误声明。

**留给实现者的验收标准。** 关闭真实模型，直接喂入最有说服力的错误声明。只要产物仍是 `24`，系统就不得把它展示为“已验证为 42”。然后反过来做一次，给出正确产物和过期证据，验证系统能够重新检查而不重复写入。

---

[上一篇 11 · 回到上一轮，哪些东西真的回去了？](11-workspace.md)　·　[专栏目录](../README.md)　·　[下一篇 13 · Skill、插件、MCP 和 Hook，分别在扩展什么？](13-extensions.md)
