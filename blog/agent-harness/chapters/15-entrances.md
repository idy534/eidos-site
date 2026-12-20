# 没有人守着屏幕时，谁把请求送进 Run？

早上九点，定时任务要生成日报。九点零一分，群里有人又发来一句“今天的报告出了吗”。此时工作区正等一次网络权限确认。三条消息可以都出现在同一个产品里，但不能都被当成“用户要求再跑一遍”。

本篇把个人助理、定时任务和消息渠道放在一起读。它们都要解决四个问题。谁发起、投给谁、何时算接收、失败后能否重试。

![三种入口保留各自的来源和条件，再把已接收的工作交给运行时。](../figures/15-entry.svg)

## 个人助理先决定这句话属于哪件事

“把比较也加上”是一个很好的测试输入。假如同时有两份报告在生成，模型可以提出它最可能指向的工作，但提议到达时，用户可能已经取消了那条消息。

[PersonalApplication 的路由处理](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/personal.py#L523-L647)结合输入、工作目标和候选动作，可能进入新工作、跟进、澄清等路径。真正接收工作时，[PersonalRepository.accept](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/personal.py#L578-L601)在事务里检查当前消息和尝试，核对附加消息仍处于预期状态与版本，再创建和关联 Run。[迟到提议测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_personal.py#L182-L203)让模型先阻塞，用户在它回复前取消。模型恢复后仍提出新工作，最终没有创建工作项。

这说明路由模型适合提供建议，执行权要回到当前有效的业务状态。把模型的一个分类标签直接连到启动函数，中间就少了这次检查。

### 等待审批时新消息算不算批准

[一条端到端夹具](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_personal.py#L138-L159)让 A 工作请求联网。用户随后给 A 补充“加上比较”，又让 B 独立工作。A 的补充先处于 `held`。B 能给出结果，A 此前的审批依据里仍只有最初输入。等旧审批被拒绝，补充才真正注入。

[补充消息分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/personal.py#L598-L630)保留了“已收到”和“已投递”的区别。面向用户，界面至少要让人知道补充尚未生效。不能把“别继续改”悄悄压在等待队列里，还让用户以为已经停下。明确停止仍应有可定位、能确认结果的动作。

## 定时器只决定何时醒来

[AutomationScheduler.tick](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/automation_scheduler.py#L89-L137)维护下一次触发时间的内存缓存。它比较墙钟和单调时钟的变化，遇到重置和时钟异常会清空缓存，重新计算未来的触发时间。缓存里已有的到期项，在所引分支的迟到时间小于 60 秒时才尝试领取。

这不等于“离线时错过的任务都会补跑”。[过期单次任务测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_automations.py#L279-L289)检查了暂停且不追赶的行为。产品如果要支持补跑，就需要再定义允许补多久、累计几次、是否逐个补，以及补跑外部动作需要什么授权。

真正防重的是[持久领取](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/automations.py#L167-L188)。它检查任务是否有效，是否已有相同任务和计划时刻的记录，是否已有准备中或执行中的工作。碰到忙碌情况，可以把这次发生记录成 `skipped` 并保留原因。

系统还要防止另一种情况，定时器醒来以后，用户刚修改了任务配置。[accept](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/automations.py#L235-L254)会再次核对准备状态、版本、启用状态、目标绑定和占用情况。通过后，它在同一写入范围内创建 Run、记录来源、更新这次触发的状态。一次性任务在提交运行时暂停，原因为 `one_shot_fired`。它并没有等任务通过业务验收才暂停。

[重复领取测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_automations.py#L208-L226)还检查了一处细节。这个自动任务的输入没有获得普通用户输入的记忆资格，真正的用户消息仍有。这样就减少了把重复的固定指令当成用户新偏好的机会。[失败回滚测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_automations.py#L229-L242)则检查接收失败时的事务一致性。

## 渠道接收和渠道发送要用两种重试策略

[接收过滤](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/channels.py#L24-L25)先判断当前配置是否启用、是否属于相应的会话类型或提及。[入站仓储](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/channels.py#L57-L78)根据连接、客户端和消息标识建立稳定身份，重复消息不会创建第二条相同待处理记录。[提交 Run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/channels.py#L102-L116)时再次检查连接配置和消息状态，把发送者、会话等来源与 Run 一起记录。

这能应对“上游重发同一条消息”。如果用户换个入口重新问了一遍，即使内容相同，也不属于同一消息标识。九点的日报与九点零一分的追问要不要合并，是业务意图问题。我的建议是先查询原工作的状态，再根据目标和用户意图选择复用、补充或新建。不能对输入文本做简单去重。

出站更困难。[ChannelService](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/channel_service.py#L129-L159)领取消息，再执行发送并结算。[记录仓储](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/channels.py#L183-L208)可以按明确的重试标志和次数让消息回到待发。若应用在发送期间退出，恢复逻辑会把仍处于 `sending` 的记录改成 `unknown`。分段最终答复的前一段未确认时，后续部分也会受到限制。[断点测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_channels.py#L272-L281) · [发送中取消测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_channels.py#L293-L316)

## 两种发件箱，为什么一个重投，一个停下

把这里和[第 10 篇](10-events.md)对照，会得到一条很实用的设计规则。先确定接收端能不能消化重复，再决定生产端怎样恢复。

| 对象 | 会发生的重复 | 本版源码或实验给出的处理 |
|---|---|---|
| 本地标题更新 | 对同一会话设置相同标题 | 确认标记丢失后，实验观察到两次通知 |
| 一次定时触发 | 同一任务，相同计划时刻再次被领取 | 仓储按任务与时间识别，避免第二次领取 |
| 渠道入站消息 | 服务把同一条消息再送来 | 按来源和消息身份约束接收 |
| 渠道出站消息 | 对方可能已经收到，但本地没有完成记录 | 重启把发送中的记录留为未知，不自动当成未发送 |

有个灰区值得继续优化。[单次任务重新安排测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_automations.py#L245-L257)人为给前一次已取消的 Run 留下待核对标志，再把任务改到新的时间。新安排可以成立，旧风险也还在。这是一次新的计划，和自动重放旧意图不同。若两次计划操作的是同一张工单，业务上仍有重复影响的可能。建议针对有外部影响的周期任务展示上一轮未决项，并提供按业务对象检查的入口。

**练习。** 给日报任务设计四个不同的状态文案，分别对应“已排期”“已启动”“文件验收通过”“收件人是否收到仍未知”。如果一句“已完成”会覆盖其中两种互相矛盾的状态，就值得继续拆分。以上渠道结论来自本地代码与测试替身，没有真实群聊投递。

---

[上一篇 14 · 两个 Agent 各自改对了，为什么合起来还会错？](14-agents.md)　·　[专栏目录](../README.md)　·　[下一篇 16 · 评测器给了满分，为什么答案却是 142？](16-evaluation.md)
