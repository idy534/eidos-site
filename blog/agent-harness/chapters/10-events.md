# 一次提交，两次通知。到底重复了什么？

我让 Eidos 修改了一次会话标题。数据库里只有一条标题更新事件，接收函数却看到了两条相同通知。没有第二次修改，也没有第二个模型。

这个小实验解释了为什么可靠的 Harness 需要好几份看起来相似的记录。它还解释了另一个问题，用户按下“停止”以后，为什么界面不能立刻宣称一切都已结束。

![SQLite 同一事务内保存业务状态、事件和待投递记录。发送与标记已发送之间有独立的失败窗口。](../figures/10-outbox.svg)

## 一个事务里该有什么

[transition_run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/transitions.py#L33-L112)先查当前状态，检查允许的状态转换，再用旧状态作为更新条件。更新行数不符合预期时就报错。接着它通过同一数据库连接追加状态变化事件。

[append_event](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/events.py#L282-L329)校验事件载荷，向 `events` 追加一条有序记录，再向 `event_outbox` 插入一条 `pending` 记录。下面是省略字段的教学 SQL。真实代码还有状态检查、载荷验证和其他关联更新。

```sql
BEGIN;
UPDATE runs SET status = 'succeeded'
WHERE id = :run AND status = 'running';
-- 调用方必须检查本次实际更新了一行
INSERT INTO events (...) VALUES (...);
INSERT INTO event_outbox (event_id, status)
VALUES (:new_event_id, 'pending');
COMMIT;
```

业务表回答“现在是什么状态”。事件回答“发生了哪次变化”。Outbox 即事务发件箱，回答“哪次变化还需要送出去”。要验证它们的原子性，可以让写事件失败，再检查业务行有没有被提前改掉。[事件回滚测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5c_event_outbox.py#L186-L207)和[目标创建与结算回滚测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_goals.py#L259-L285)覆盖了这类边界。

如果只有提交后的一次内存回调，进程在提交与回调之间退出，恢复程序就缺了待办记录。反过来，先推消息再提交，一旦数据库回滚，界面又会看到一条没有对应事实的更新。Outbox 同时解决了这两种顺序问题。

## 为什么仍会重复

[待投递查询](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/storage.py#L344-L377)按事件编号升序返回 `pending`。投递器在[锁内投影事件并逐条通知](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/event_delivery.py#L50-L149)。它先调用 `notify`，成功后再更新 `mark_outbox_delivered`。两行之间隔着一次可能失败的写入。

| 观察项 | 正常对照 | 通知返回后，让本地确认写入失败 |
|---|---:|---:|
| 数据库里的标题更新事件 | 1 | 1 |
| 重开前接收次数 | 1 | 1 |
| 重开前待投递数 | 0 | 1 |
| 重开并再次投递后的累计接收次数 | 1 | 2 |
| 最后待投递数 | 0 | 0 |

[实验脚本](../labs/outbox_probe.py) · [回调原始记录](../evidence/outbox.json)

脚本在临时数据目录中执行真实的标题变更。接收端是收集参数的 Python 回调。故障组只替换发送方更新“已投递”标记的那一次调用，抛出异常，关闭并重新打开状态库，再投递剩余事件。它没有启动桌面，也没有模拟用户肉眼看到两次提示。能下的结论是**这个边界允许同一条持久事件对应多次通知**。

如果把“已投递”挪到回调之前，会把重复风险变成漏投风险。若要支持恢复，接收端最好能处理重复。实践里，给同一会话重复设置相同标题通常影响有限。若事件消费动作是未读计数加一、再次弹出审批或触发外部消息，就要按业务标识去重，或重新读取权威状态。

### 哪些投影带有事件编号

[事件投影代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/event_projector.py#L83-L97)把 `eventId` 放进 `sidebar/pinsChanged`，而 `session/titleUpdated` 在这里带的是会话标识和标题。实验也记录了标题通知中不存在 `eventId`。侧栏置顶的[接收代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/desktop/renderer/src/app/useSidebarPins.ts#L70-L74)会忽略旧编号，再触发刷新。这个行为不能推广到每一种通知。

我的建议是优先检查非幂等消费点，给它们提供可稳定识别的变更编号，或用通知触发一次状态读取。不能仅为追求形式一致，给每段流式文本套上持久化事件的成本。Eidos 本身也有[瞬时发布接口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/events.py#L91-L107)。

### 有序也会带来等待

[投递实现](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/event_delivery.py#L86-L147)在投影失败或管道出错时记录失败并返回。[断线和顺序测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5c_event_outbox.py#L84-L115)验证前面尚未送达的事件不会被后面的悄悄越过。[部分失败测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5c_event_outbox.py#L137-L163)则让第二条发送失败，重试后第一条没有再发。

这和上面的实验不矛盾。项目测试里的第一条已完成本地标记，实验故意让这一标记没写成。排障时要问失败到底落在第一条确认之前还是之后。顺序还有代价，前面的坏事件可能延迟后续事件。监控最老待投递记录的年龄，通常比单独统计队列长度更能暴露这个问题。这是监控建议。

## 取消有同样的时间差

用户点了停止，后台线程也看见了停止信号。这时可能还有进程在退出、输出在排空、模型请求在返回。若界面先显示“已取消”，用户可能立即开始第二次工作，和还没停下的第一次撞在一起。

[Supervisor.cancel_run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L418-L463)区分有没有活跃句柄。有句柄时先记取消请求、设置取消事件，释放审批等待，再等待线程退出。超时会记录 `RUN_CANCEL_TIMEOUT`。[回归测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5a_runtime_lifecycle.py#L834-L849)刻意让工作线程看见取消却暂时不退出，断言数据库尚未写成 `canceled`。放开线程后才确认终态。

另一边，[回答提交路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1625-L1649)还检查是否已经请求取消。若消息比取消晚到，它不能照常把 Run 改成成功。即使最终得到 `canceled`，在取消之前已经落盘的文件仍需单独检查。

## Shutdown 比取消一个 Run 多做什么

[关停路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L723-L817)处理多个 Run、维护任务、审批与 Hook 等资源，并检查工作线程、模型租约、受管任务和登记的活动资源。未满足静止条件时返回超时并保留诊断。满足条件后进入 `QUIESCENT`。这是 Supervisor 的生命周期状态，和某个 Run 成功无关。

**可以直接复用的测试方法。** 用两道同步信号控制参与者。第一道告诉测试“工作线程已经看见取消”，第二道由测试决定“现在才允许退出”。在两道信号之间检查状态。这样能精确验证一个竞争窗口，减少依赖“睡 100 毫秒，希望另一个线程正好运行到那里”的运气。[关停等待](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5a_runtime_lifecycle.py#L1064-L1073) · [超时测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase5a_runtime_lifecycle.py#L1103-L1119)

---

[上一篇 09 · 文件写完，进程消失了。重启后敢再写一次吗？](09-recovery.md)　·　[专栏目录](../README.md)　·　[下一篇 11 · 回到上一轮，哪些东西真的回去了？](11-workspace.md)
