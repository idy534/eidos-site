# 两个 Agent 各自改对了，为什么合起来还会错？

后端同事把 `user_id` 改成 `userId`，前端同事保留了对 `user_id` 的读取。两边的单元测试可能都绿，接口组合却坏了。把同事换成两个 Agent，问题不会消失，还会多出几个新的问题。它们是否见过相同版本？能不能写同一个目录？谁对最终集成负责？

![父任务发出独立工单，子任务回传消息和代码交付，集成后还要运行联合验收。](../figures/14-team.svg)

## 先决定要不要并行

我的判断顺序是先画依赖，再数 Agent。独立的证据搜集、两个互不重叠的实现、做完后的独立复核，都有合理的并发空间。如果第二步必须等第一步决定字段语义，让两个实施者同时猜，增加的通常是返工。

对上面的迁移，我会这样切分。这里使用假设的迁移案例。

| 角色 | 输入 | 交付 | 写入范围 |
|---|---|---|---|
| 主任务 | 兼容期、示例请求和响应 | 锁定接口约定、最后集成 | 契约和集成夹具 |
| API 实施者 | 同一份冻结契约 | 服务端改动、旧客户端回归结果 | 后端独立工作树 |
| 客户端实施者 | 同一份冻结契约 | 新旧字段兼容读取和测试 | 客户端独立工作树 |
| 复核者 | 已合并的版本与最初要求 | 跨端测试证据、未决风险 | 只读，若需执行则另行授权 |

第 11 篇已经说明，两个根挂在一个项目里不等于两个根都隔离。上表的独立工作树要分别核实。若客户端仍指向共享目录，就给它分配唯一写入者，或先建立独立环境。

## 子 Agent 的边界到底在哪里

[SpawnAgent](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/collaboration.py#L14-L46)要求任务描述能独立理解，工作区缺省是 `shared`，可选择 `worktree`。这意味着“请帮忙看看”往往信息不足。一个可用的任务至少应说清输入、允许改动的范围、预期交付和停止条件。

[spawn 入口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/collaboration.py#L115-L150)先查是否已经创建过同一委派，再解析角色与模型。需要隔离时准备工作树。若持久化失败，它只放弃本次准备的环境。[仓储](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/collaboration.py#L296-L351)还检查容量和父任务关系。当前代码把每个父 Run 的委派数限制为 16，[调度 SQL](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/runs.py#L458-L484)对同父正在运行或收尾的子执行另设 8 个并发上限。这里谈的是这套子 Agent 机制，不能把数字当作全系统线程数或团队规模。

Codex 的 [多 Agent v2 入口](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/handlers/multi_agents_v2/spawn.rs#L94-L147)会解析任务消息、分叉模式和角色，并交给线程创建逻辑。读同类实现时，最好追到“子任务真正收到的第一份请求”，不能仅凭工具名字推断它复制了父任务的全部历史。

## 等待本身也会占用资源

普通等待可以把需要等待的对象记录下来，在条件满足时重新进入调度。父任务如果还持有活跃 Shell，情况就变了。释放当前 Worker 可能连带关闭那条终端。

Eidos 的 [wait 分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/collaboration.py#L178-L229)为这种情况提供 `keep_worker`。它保留资源拥有者，循环检查取消等条件，并避免在等待期间占着数据库事务或共享执行许可。代价是仍要保留这个 Worker。设计线程池和并发上限时，应该把“正在推理”和“为资源存活而等待”分开计量。

消息也有自己的交付时刻。子任务写入了消息、父任务准备把它放入上下文、模型接受了本次请求、系统保存了已读回执，是连续的几个阶段。[交付记录代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/collaboration.py#L236-L269)和[回执前取消测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_agent_result_delivery.py#L214-L231)说明，父任务在这个窗口被取消时，不能把尚未妥善处理的消息直接消费掉。[父任务取消测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_collaboration.py#L782-L815)还会检查新的迟到子消息被拒绝。

## 交付代码时先看三个版本

工作树合并有三个输入。`base` 是子任务开始时的版本，`current` 是主任务现在的文件，`result` 是子任务交付的文件。Eidos 的[集成工具](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/agent_integration.py#L65-L136)对这些值做比较，必要时尝试文本合并。

| 关系 | 合理动作 |
|---|---|
| `current == result` | 目标内容已在，不重复写 |
| `current == base` | 主任务没有改这个文件，可以采用子任务结果 |
| 三份文件都存在且两边都改了 | 尝试三方合并，检查冲突 |
| 删除与修改碰撞，或内容冲突 | 停止这次冲突交付，保留主任务现状 |

[项目测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_agent_workspaces.py#L165-L196)从五行文本开始。主任务改第一行，子任务改第五行，同时新增一个文件、删除另一个文件。集成后两处修改都保留，重复集成被识别。第二轮双方改到冲突位置，主任务文件保持原样。这个用例在本机通过。

文本合并干净，仍可能出现开头的字段错配。因此，集成后要在合成版本上重跑接口测试。两份合并前的通过记录不能替代它。

## 团队机制又多解决什么

子任务适合把一次大工作分出去。团队还需要任务依赖、持久成员、提案确认、审查和里程碑。[团队端到端测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_teams.py#L290-L361)中，负责人提出名单后等待用户确认。确认以后团队能力发生变化，成员得到待执行任务。负责人当前 Run 已经成功结束时，团队任务仍可处于进行中。

[依赖写入](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/teams.py#L755-L773)会拒绝不存在的依赖、自身依赖和环。[里程碑逻辑](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/teams.py#L682-L744)与[评审门槛测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_teams.py#L534-L581)说明，提交和放行可以分成两个动作。团队按任务集成交付时，[工具按任务保存的交付编号取内容](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/agent_integration.py#L179-L200)，避免成员后来改动的工作目录悄悄取代待审版本。

### 谁的证据，能证明到哪一步

不同会话可以都有一个叫 `call_0` 的供应商调用号。[团队证据查询](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/teams.py#L775-L795)在提交者自己的会话和相应子会话范围内查找，检查条目类型。[重复调用号测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_teams.py#L238-L249)正是这个边界的反例。

这是比一段无来源文字更容易复核的证据。仍需追问三件事。引用的命令是否成功？它真的覆盖了这条要求吗？集成以后版本变了吗？所引归属检查本身不回答这三问。

同理，[授权查询](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/runs.py#L696-L746)让子任务或成员在条件满足时使用仍活跃的上级 Run 范围授权，但会过滤负责人专属的需人工确认授权。[成员继承测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_teams.py#L659-L688)把普通授权与高风险授权分开了。不要把共享上下文、共享工作区和共享所有权限当成同一开关。

## 用什么指标判断协作值得

在同一任务上先跑单 Agent 基线，再固定模型、仓库版本、允许使用的工具和总预算，比较分工后的联合验收率、墙钟时间、总用量、人工干预和冲突次数。若 API 用 6 分钟、客户端用 5 分钟、集成用 4 分钟，理想并行下界是 `max(6, 5) + 4 = 10` 分钟，顺序执行是 15 分钟。额外调度和冲突返工超过 5 分钟，时间收益就消失了。这是算例，没有测量 Eidos 的真实速度。

**练习。** 把复核者也改成可写角色。现在谁负责确认它修完以后，前面的验收记录仍有效？更稳定的设计是把复核发现、修复授权和修后复测分成三条记录，给最终集成设置一个明确负责人。

---

[上一篇 13 · Skill、插件、MCP 和 Hook，分别在扩展什么？](13-extensions.md)　·　[专栏目录](../README.md)　·　[下一篇 15 · 没有人守着屏幕时，谁把请求送进 Run？](15-entrances.md)
