# 模型说完成了，文件在哪里？

我给程序布置了一个只有两个字节的任务。工作区应该有一个 `answer.txt`，里面只有 `42`，末尾也不能有换行。

第一组反例里，我没有创建这个文件。程序如实报告了 `file_unavailable`。再往下翻一条记录，目标却变成了 `complete`。

两条记录都是真的。要弄清哪条能交给用户看，我们得沿着一条工具调用，走完模型、执行器、数据库和文件系统。

![三个问题要查三个地方。Run 查执行，Goal 查声明，文件查内容。](../figures/01-proof.svg)

## 先把模型固定住

这次我故意让模型犯一个可重复的错误。脚本模型先申请登记交付物，再提交同一句“已核对，文件只有 42”，最后给出文本答复。每次都使用新建的临时工作区和数据库。模型回复由脚本提供，工具分发、文件检查、执行循环和 Goal 结算走 Eidos 的代码。实验从仓储接口接入，省掉了桌面、RPC 和在线模型。

| 文件的初始内容 | 登记交付物 | Run 终态 | Goal 终态 | 我用字节比较验收 |
|---|---|---|---|---|
| `42` | `ok` | `succeeded` | `complete` | 通过 |
| `24` | `ok` | `succeeded` | `complete` | 失败 |
| 文件缺失 | `file_unavailable` | `succeeded` | `complete` | 失败 |

[实验脚本](../labs/goal_probe.py) · [八组原始记录](../evidence/goal.json) · [复现环境和步骤](../LABS.md)

`42` 和 `24` 一样长。这个细节很重要。一个只查路径和大小的验收器，在第二行也会给绿灯。Eidos 的 [DeclareOutputsAdapter](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/declare_outputs.py#L63-L104) 会检查路径、读取文件元数据，再复查整批文件的版本。它明确限定了自己的职责。第二行的 `ok` 只代表登记可以成立。

第三行更有意思。登记已经失败了，完成声明仍然生效。[GoalEvidence](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/goal.py#L22-L35) 接受需求和证明两段文字。[declare](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L355-L375) 会拒绝空证据、过期目标、已请求取消的 Run 等情况。[settle_goal_run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L106-L143) 确认声明仍适用于这次目标，把完成原因记为 `model_declared`。在这条路径里，结算代码没有重新打开 `answer.txt`，也没有要求前一个 `declare_outputs` 成功。

这给出一个边界清晰的结论。**当模型提交了不实文字时，当前这条 Goal 完成路径允许它通过。** 实验没有测自然发生频率。三行也不能换算成产品错误率。我们主动安排了其中两次失败。

## 我怎样理解 Agent Harness

把模型看作一个会提议下一步的函数。它看到一组消息和工具说明，可能返回文字、一次调用、几次调用，或者一个无法解析的答案。真正打开文件、向外发送请求、等人批准、保存记录、决定是否继续的，是模型周围的程序。本文把这套程序叫作 **Agent Harness**，简称 Harness。

有三件事很容易混在一起。

- **模型推理**决定“按现有信息，我想做什么”。脚本模型也能扮演这个角色，因而适合测试控制流程。
- **执行机制**决定“当前是否允许做，执行后系统知道什么”。权限、并发、历史、恢复和失败处理都在这里。
- **任务验收**决定“用户要的结果是否成立”。验收可能是字节比较、回归测试、业务对账，也可能只能由人判断。

Harness 团队常常三件都参与。写提示、做工具、构建评测环境也都是工程工作。为了让结论可以回到源码，下面讨论的中心是运行时。评测用的 test harness 在[第 16 篇](16-evaluation.md)单独讲。

## 从一个能跑的循环开始

下面是教学伪代码，省去了流式文本和错误处理。先找出它会在哪几处撒谎。

```python
history = [user_request]
while True:
    reply = model(history, tools)
    history.append(reply)
    if not reply.calls:
        return reply.text
    for call in reply.calls:
        result = tools[call.name](**call.args)
        history.append(tool_result(call.id, result))
```

这段代码有一个值得保留的设计。工具返回值要和原始调用配对，再交回模型。若模型同时请求两个文件，丢掉调用标识就可能把 A 的内容当成 B。[Eidos 的回合测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_agent_loop_follow_up.py#L55-L91)观察了第二次请求里的 `tool_result`。[工具历史表](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/schema.py#L232-L255)分别存放供应商调用号、本地记录号、批次顺序和结果。

接着从里往外加约束。每一行都对应一次具体失败。

| 如果发生了这件事 | 最小循环缺了什么 | 去哪里读 |
|---|---|---|
| 用户又补了一句“先别改” | 在成功提交前重新检查输入和取消 | [执行循环](02-loop.md) |
| 响应只收到半个参数就断线 | 保留请求尝试，隔离未完成输出 | [模型适配](03-model.md) |
| 前文太长，把“禁止发版”挤掉了 | 预算、规则重建和可回读证据 | [上下文](04-context.md) · [压缩与记忆](05-memory.md) |
| 工具名合法，参数却指向了另一个工作区 | 注册契约、目标身份和权限检查 | [工具](06-tools.md) · [授权](07-permissions.md) |
| 命令还活着，父任务准备结束 | 管理进程、输出和取消 | [Shell](08-shell.md) |
| 文件已经写入，进程来不及记结果 | 先记意图，恢复时识别未知 | [故障实验](09-recovery.md) |
| 数据已提交，桌面却没有收到通知 | 事务发件箱与重新读取 | [事件和取消](10-events.md) |
| 用户要回到上一个版本 | 区分对话历史、工作区和外部系统 | [回退与分叉](11-workspace.md) |
| 模型答完了，任务仍不满足需求 | 独立验收和明确的停止条件 | [目标](12-goals.md) · [评测](16-evaluation.md) |
| 一个插件或子任务代表用户行动 | 明确来源、授权、结果归属 | [扩展](13-extensions.md) · [协作](14-agents.md) |

## 再做一次反向实验

我把正确的文件放回去。这次脚本先声明完成，又调用了一次只读的 `read_file`，随后结束。文件仍然正确，Run 成功，Goal 却保持 `active`。如果把最后的读取去掉，改成提交空的证据列表，工具会返回 `goal_evidence_required`，Goal 也保持 `active`。

[结算查询](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/goals.py#L134-L143)会寻找比声明更晚的工具调用。哪怕最后的读取没有改变文件，模型也可能刚刚看到了足以推翻原判断的新材料。系统要求它依据更新后的信息重新表态。这是一个有代价的保守选择。它能拦住陈旧的声明，也可能多需要一次声明。

现在可以把第一张表倒过来看。文件正确，目标可能未结束。目标结束，文件可能不合格。这两个方向都出现过，说明我们要分别记录它们。

## 读源码时随手画四列

| 谁提议 | 谁准许 | 谁观察 | 谁验收 |
|---|---|---|---|
| 模型提出 `declare_outputs` | 当前 Step 的可用工具和参数校验 | 文件读取器观察元数据 | 登记工具只对元数据负责 |
| 模型提出 `update_goal` | Goal 仓储检查版本和运行状态 | 数据库观察声明及后续调用 | 当前路径采纳模型声明 |
| 实验者要求只有两个字节 | 实验只读取自己的临时文件 | Python 读取实际字节 | `target.read_bytes() == b"42"` |

下次看到“支持自动验证”，可以直接问最后两列。观察了什么，谁定义通过条件，结果是否还对应当前版本。对纯分析任务，可能根本没有文件可检查。那就检查引用、推导和未知项，或者给人保留判断权。

**留一道题。** 如果模型先读到了 `42`，用户随后把它改成 `24`，你会继续采纳第一次读取吗？我的做法是保留第一次读取作为历史，在提交验收结论前检查版本是否仍匹配。一旦改变，旧证据失去对当前文件的证明力。[第 12 篇](12-goals.md)会把这个思路写成可实现的规则。

---

[专栏目录](../README.md)　·　[下一篇 02 · 一次发送，为什么可能唤醒模型很多次？](02-loop.md)
