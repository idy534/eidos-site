# 流断在半句话，下一次要重试什么？

Agent 已经写好文件，开始解释修改。屏幕刚显示“我改了第一处”，连接断了。要是把整个任务放进一个 `retry` 装饰器，下一次可能会把同一行再追加一次。

在网络请求外侧写重试很容易。难点在于先划出允许重复的那一小段。

![一个请求组内有两个尝试。第一次失败留下独立草稿，第二次使用相同上下文。已提交的写入在组外。](../figures/03-retry.svg)

## 适配器要保留模型原本表达的差异

先读 [ModelClient 协议](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/client.py#L214-L233)。调用方传上下文、取消信号、文本回调和工具定义等信息。模型返回的内容被整理成 [ModelResponse](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/client.py#L136-L170)。开发新适配器时，下面三组字段值得分别保存。

| 问题 | 必须区分的内容 | 混在一起会发生什么 |
|---|---|---|
| 刚才说的是什么 | 可展示文字、消息阶段、是否要求结束当前回合 | 进度更新提早结束任务 |
| 模型要求执行什么 | 调用标识、工具名、结构化参数或原始自定义输入 | 补丁在 JSON 往返时失去预期格式，或者结果配错调用 |
| 这次请求怎样结束 | 结束原因、用量、失败原因、重试信息 | 将截断当成成功，将额度耗尽当成网络抖动 |

[函数与自定义调用的载荷](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/client.py#L61-L118)分开建模。函数型工具接参数对象。自定义工具可以接原始文本。恢复历史时，适配器还要将配对的工具返回组织成供应商接受的消息序列，见[历史编码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/pydantic_ai_client.py#L781-L828)和[自定义历史转换](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/pydantic_ai_client.py#L862-L893)。

有些模型提供原生的进度或最终阶段，有些没有。[resolve_response_phase](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/response_phase.py#L17-L29)在原生阶段一致且可识别时保留它。混合阶段被展平时返回未知。缺少原生阶段、有工具调用时才据此推断为进度。协议不知道的事，适配器没有义务替它猜一个“最终答案”。

## 三个时刻，三种不同的成熟度

把一个流拆成下面三步。中间的 JSON 是为了讲解而缩写的输入片段。

```text
t0   text delta        “我准备修改……”
t1   arguments delta   {"path":"receipt.txt","content":"on
t2   response ended    finish_reason = length
```

**可以显示**。文字可以由 [AssistantStreamWriter](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/assistant_stream.py#L50-L128) 分批写到当前助手条目。用户知道程序还在工作，这段文字将来仍可能被标为失败。

**可以解析**。参数分片必须等到协议有足够信息才可解析。即使中途恰好收到语法完整的对象，供应商稍后仍可能给出截断或错误的结束原因。

**可以执行**。在 [Pydantic AI 响应映射](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/pydantic_ai_client.py#L921-L978) 这条路径，状态表明未完成，或结束原因为 `length`、`content_filter`、`error` 时，代码不遍历其中的工具调用。对于允许解析的响应，如果参数无效，程序报协议错误。只有形成完整调用后，才轮到工具注册表和权限系统。本段只描述所引适配器，其他适配器要单独检查。

这三步不能偷换顺序。把码流翻译为事件时，可以早一点让人看到文字。文件写入必须等到完整调用获得许可。

## 同一次请求可以有多个写入者吗

[采样代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/sampling.py#L165-L193) 读取当前运行快照，核对尝试记录绑定的快照，再把快照中的上下文、指令和工具定义交给模型。看似多查了一次数据库，实际解决了一个并发问题。

假设第一个连接在超时后又吐出一小段内容，第二个连接已经开始回答。如果共用一个草稿，屏幕上就会出现两份回答拼成的第三份文字。

[可见流中断测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_model_retry_recovery.py#L112-L139) 给了非常具体的断言。本次定向运行覆盖了它。

| 字段 | 第一次请求 | 恢复请求 |
|---|---|---|
| `request_group_id` | 同一组 | 同一组 |
| `retry_index` | 0 | 1 |
| `assistant_item_id` | 第一条 | 另一条 |
| 条目状态 | `failed` | `completed` |
| 模型上下文 | 原上下文 | 与原上下文相等 |

测试还让第一条流在迟到时写入新文本，并试图结束旧尝试。前者收到状态错误，后者返回失败。**请求组负责把一次逻辑请求串起来，尝试标识决定谁仍有写入资格。**

## 四类“再来一次”

1. **传输恢复**。可重试错误发生后，在当前请求组内等待，核对取消和期限，以冻结的上下文创建新尝试。[采样异常分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L959-L992)
2. **协议修复**。返回值不符合约定，程序补充纠错信息。`protocol_repair` 检查错误计数和收敛信号，允许一次有限修复。[判断](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/decision.py#L16-L19) · [调用](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L1053-L1089)
3. **容量恢复**。信息太多时，原样请求一次通常仍会太大。程序会重新安排上下文，必要时改变投影。[上下文恢复路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L899-L958)
4. **工具再执行**。这会碰外部世界。已提交的工具结果通常应该回读。只有弄清上一次的结果和新的执行条件后，才有依据决定是否再次动作。[故障实验](09-recovery.md)

[退避算法](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/retry.py#L89-L111)取本地指数退避时间和服务端建议等待时间中的较大值，再加随机抖动。[截止判断](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/sampling.py#L499-L526)会拒绝在窗口结束时或之后才开始的重试。举个计算例，若还剩 8 秒，服务端要求等待 12 秒，本轮就不能靠截短等待来继续。这里的秒数是例子，配置和总尝试次数还要看[实际构造策略的地方](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/sampling.py#L216-L231)。

**有个读源码的小陷阱。** [通用 retry_decision](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/model/retry.py#L63-L86)会检查是否已经发出完整工具调用、是否已提交工具结果。但上面这个 `_terminal_retry_decision` 调用点构造状态时并未显式传入这两个值。不能只凭策略类型里有两个布尔字段，就断言每种流都自动防止了重复执行。这里更强的证据来自响应映射、尝试作用域，以及下面的实测。

## 让一次写入活过断线

[回归测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_model_retry_recovery.py#L188-L234)先通过 `apply_patch` 新增文件，或使用 `run_shell` 追加一行，再让后续解释请求输出一小段文字并断线。脚本在新请求里给出正常答复。两种参数都已在本机通过。断言同时查文件内容和工具表计数。

为什么要加 Shell 版本？新增文件执行两遍，第二次可能因文件已存在而失败，最终文件仍像是正确的。追加命令执行两遍就会留下两行。再查工具表，可以发现那些尝试过第二次、恰好没改变最终文件的路径。该测试使用受控工作区和脚本化错误，只验证这一故障位置。

Codex 的 [Responses 重试实现](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/responses_retry.rs#L88-L160) 还展示了另一个维度。达到某些重试条件后，如果客户端支持切换传输，可以从 WebSocket 回落到 HTTPS。它会尊重服务端给出的等待期限，特定连接故障还有受功能开关约束的路径。这里说的是模型连接，和 Eidos 桌面到 Python 的本地通信无关。

**带走一个测试习惯。** 问“重试成功了吗”之前，先写下这次允许增长的计数。在这个例子里，模型尝试数可以增加，已完成工具调用数和文件行数都应保持为一。

---

[上一篇 02 · 一次发送，为什么可能唤醒模型很多次？](02-loop.md)　·　[专栏目录](../README.md)　·　[下一篇 04 · 128,000 个 token，到底还能放多少代码？](04-context.md)
