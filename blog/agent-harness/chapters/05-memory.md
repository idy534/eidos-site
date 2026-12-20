# 同样一句「17 passed」，为什么有的不能写进摘要？

把这行文字放进三个地方。一份教程写着 `17 passed`。一个测试进程输出了 `17 passed`，最终却以 1 退出。另一个进程输出相同的文字，正常退出，输出完整。

如果摘要只留下“17 项测试通过”，读者就再也分不清这三段历史。Eidos 用一个真实的参数化测试把它们分开了。这也是我在这套源码里最想让读者亲手跑一次的地方。

![四份相同文本经过来源、进程状态和输出完整性检查，只有一份可作为执行验证。](../figures/05-grounding.svg)

## 摘要要验证到什么程度

[测试用例](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_context_compaction_continuity.py#L119-L134)构造了四份记录，要求摘要模型都尝试给出 `verification`。下表各行都在本次定向测试中运行过。

| 文字来源 | 其他条件 | 进入摘要的类别 |
|---|---|---|
| `read_file` 读到教学示例 | 文件里有字面量 | `unverified` |
| `run_shell` | 成功、已退出、退出码为 0，未标记输出不完整 | `verification` |
| `run_shell` | 退出码为 1 | `unverified` |
| `run_shell` | 退出码为 0，`outputComplete=false` | `unverified` |

[ground_note](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/summary_evidence.py#L77-L116)先按条目编号找来源。引用必须能从对应原文或受约束的模型视图里找到。凭空捏造来源、使用记忆工具自证、编造引文，都会受到限制。对来自非用户消息的“用户决定”，它会降级为未验证。声明是执行验证时，还要看 [_execution_quote](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/summary_evidence.py#L63-L74)。

这里有两处细节。第一，缺少 `outputComplete` 和明确写了 `false` 的处理不同，旧格式可能没有这个字段。第二，该函数检查引文是否确实出现在 stdout 或 stderr。它无法判断输出这句话的程序是不是你想跑的测试。一个只打印字样并正常退出的程序，也可能满足这组局部条件。

所以，`verification` 在这里证明的是“某次符合条件的执行产生了这段材料”。要回答“支付回归是否通过”，还要检查命令、测试范围、实际收集到的用例和代码版本。对整套结果的信任，不能超过最窄的那条证据。

## 把一段历史缩短，有三种损失不同的操作

**第一种，老工具正文暂时不发送。** 在上一节的清理线之后，[clear_old_tool_results](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/tool_history.py#L104-L188)尝试把可恢复结果换成更短的表示。原始记录仍然可以按条件回读。这样能保留“读过哪个文件、去哪里拿详情”，但下一次请求里的模型看不到被移走的具体内容。

**第二种，把很多条事实组织成摘要。** [ContextCompactor](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/compactor.py#L136-L216)先确定可摘要的历史和近期工作集，再准备候选摘要。满足条件时使用模型辅助，随后[按预算裁剪并请求持久化](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/compactor.py#L296-L343)。这个步骤最容易引入语义偏差，例如“准备验证”被改写成“已经验证”。

**第三种，把跨任务有价值的事实放进长期记忆。** 这改变了可见范围与生命周期。即使一条偏好在当前对话真实出现，也不能据此假定它自动适用于另一个项目。长期记忆要有作用域、来源和撤销方式。

### 为什么回读还有这么多细节

假设日志里有几万个中文字符，上一页恰好停在多字节字符中间。若客户端用显示字符数直接推算下一页的字节偏移，结果可能重字或漏字。Eidos 的 [read_tool_output](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/read_tool_output.py#L41-L87) 给出调用标识、数据流、偏移和尾页等读取参数。[UTF-8 测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_read_tool_output.py#L196-L257)覆盖了从字符内部开始读取的情况。另一个[边界测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_read_tool_output.py#L174-L180)明确区分了“已到现有数据的最后一页”和“原命令的输出完整”。

这两件事在排障中差别很大。如果原始采集已经丢了尾部，分页器再可靠也还原不了缺失的内容。此时应写“没有采集到退出摘要”，保留再次核对的入口。

## 预算只差 1，为什么多保留了 29

先做一道切分题。你打算把历史的前半段换成摘要，后半段继续按原样发给模型。第 3 条消息同时发起 A、B 两个工具调用，第 4、5 条各返回一个结果。如果从第 5 条开始保留原文，模型看到的是 B 的返回值，却找不到它在回答哪个请求。

我拿 DeepSeek Harness 的[选区函数](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction-basic/src/region.ts#L100-L156)和[配对检查](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction/src/tool-pairing.ts#L28-L67)做了一个隔离实验。六条记录由我构造，权重依次是 2、5、7、9、13、3。这里的数由实验直接提供，没有跑分词器。第 1 条是系统消息，单独保留。下面只算其余消息里要保留的原文。

![保留预算从 3 增至 4，原文起点从第 6 条退到第 3 条。第 3 至 5 条必须放在同一侧。](../figures/05-cut.svg)

| 要求至少保留的权重 | 函数返回的可压缩区间，含两端 | 未被选中的非系统尾部权重 |
|---:|---|---:|
| 0 或 3 | 第 2 至 5 条 | 3 |
| 4、16、17 或 32 | 仅第 2 条 | 32 |
| 33 | 无可用区间 | 37 |

把预算改成 4，先从末尾取第 6 条，权重只有 3。加上第 5 条就有 16，已经够了。可切在第 5 条之前，B 还没有结果。再往前挪一格，A 和 B 都没有结果。一直挪到第 3 条之前，才得到一个没有悬空调用的切点。最后保留 7 + 9 + 13 + 3，共 32。**保留预算在这里是下限。为了保全一组调用，实际代价可能跳增。**

两个边界也很有趣。零预算仍留下第 6 条，因为循环先累加再比较。预算提高到 33 时，必须把第 2 条也留下，系统消息后面就没有可压缩的前缀了。再把计量快照中的第 4 个序号改掉而不改消息数，选区函数会拒绝这个过期输入。[七组区间与过期输入](../evidence/cut.json) · [复现程序](../labs/deepseek_probe.mjs)

这里的[切点检查](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction/src/tool-pairing.ts#L94-L114)只需知道某个位置之前有多少调用尚未配平。计数回到零不能独立证明每个结果都归给了正确的调用编号。上游事件合法性仍然重要。可继续读项目自己的[配对与快照测试](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction-basic/tests/compaction-basic.spec.ts#L884-L946)。本次运行的是两个文件中的选区和配对代码，未运行该项目的完整测试或摘要服务。

对照另外两套实现。Codex 的[移除首项](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/context_manager/history.rs#L685-L697)会连带移走配对项，[历史规范化](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/context_manager/history.rs#L964-L982)处理缺失结果和孤立输出，也给有名字的外部结果保留例外。Eidos 的[工具历史投影](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/builder.py#L540-L577)从同一条工具记录构造带相同调用号的调用与结果。这三段代码处理的时机不同。DeepSeek Harness 先划分摘要范围，Codex 在修改历史时维护结构，Eidos 在重建请求时构造配对。

如果要为自己的 Harness 写回归测试，可以让同一批两个调用按相反次序返回，再试着把切点放在每一对相邻记录之间。逐个核对结果能否找到原调用，以及能否找对调用。接下来再问一个更难的问题。即使结构完全合法，摘要里的结论就一定可信吗？

## 摘要入库前，再检查一次

[ContextCompactionVerifier](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/context/verified_compaction.py#L47-L136)校验来源范围、事件、工具、证据、工作区变化等，还检查是否漏掉待审批事项与未核对的副作用。前者能防止凭空添一条不存在的记录，后者防止摘要通过省略把一个风险抹掉。

这两类错误要分开测试。可以给摘要增加一个根本不存在的来源编号，也可以只删掉“还有一次远端操作未知”。第二个摘要读起来甚至会更流畅，危害却可能更大。

[持久化层](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/verified_compaction.py#L45-L100)再调用校验器。调用者传入预期状态时，它在写入路径核对状态是否已经变化。假设模型总结的几秒内，用户撤销了一个决定。保存摘要时必须考虑这段时间差。只验证“模型生成时文本符合格式”解决不了这个问题。

[连续二十轮压缩测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_context_compaction_continuity.py#L81-L98)反复加入新记录，每轮都检查关键事实、下一次模型输入、来源编号和原始结果。另一个[失败测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_context_compaction_continuity.py#L101-L116)让辅助模型失败，并尝试删除已保留的连续证据，确认拒绝后旧摘要和待投递数量不变。它们证明了固定夹具中的保持性，不能推导“任意长任务都不遗忘”。

Codex 的 [build_compaction_replacement_history](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/compact.rs#L84-L115)从当前环境重建初始上下文，拆出前缀，合并环境变化，再把上下文放回最后一条真实用户输入或摘要附近。两个实现放在一起很有启发。Eidos 的引文校验回答“摘要写进去的事实来自哪里”，Codex 这段重组回答“恢复后该让模型重新看到哪些当前条件”。设计时两问都要答。

## 长期记忆先要决定谁能读、能读多少

“请一直用中文回复”和“这个项目用整数分表示金额”看起来都是偏好，适用范围却不同。第一条可以跟随用户，第二条带到另一个项目就可能制造错误。Eidos 的[作用域解析](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/memory/repository.py#L72-L125)从会话追到项目，保留全局作用域，并在有对应项目时引入项目作用域。这里有两个维度，当前会话能接触哪些记忆，以及这些记忆里哪些值得进入本次请求。

[索引预算常量](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/memory/service.py#L57-L63)和[分配代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/memory/service.py#L915-L987)把两类索引放进同一份 200 行、25 KiB 的预算里。两者都有材料时，项目先展示，全局保留 40% 的分配份额，未用完的空间可转给另一方。若给出了可用输入量且需求超过它的 10%，代码还会按 token 收紧预算。空间小到连必要的索引说明都很难放下时，甚至可能返回空索引。这里限制的是本次投影，不能据此断言用户只能保存 200 行记忆。

所以，用户说“上次我告诉过你”，至少要查三个地方。笔记是否仍存在，当前项目和读取模式能否访问，当前请求是否拿到了相关索引或正文。把所有失败都归结为“模型忘了”，会把一部分可修复的工程问题藏起来。

Codex 在另一条[启动路径](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/memories/write/src/start.rs#L20-L94)先排除临时会话、未启用相关能力及非根 Agent 等情况。符合条件时，后台任务先清理，再检查额度，并依次进入[提取阶段](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/memories/write/src/phase1.rs#L50-L91)和[整合阶段](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/memories/write/src/phase2.rs#L48-L91)。对照起来，这两段设计分别回答“什么时候安排学习工作”和“每次推理愿意为历史材料花多少上下文”。二者都应该有独立的成本和准确性测试。

## 长期记忆更难的动作是「忘记」

用户说“这项偏好不再适用”时，索引更新只完成了一半。上一份请求可能已经带着老偏好发出，它的回复还在路上。

Eidos 的 [MemoryRepository.evidence](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/memory/repository.py#L141-L195)筛选来源有效性，区分明确的用户内容和不同类型的工具观察。助手自己写的一段话，不会自然变成下一篇记忆的已核实来源。[测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_memory_runtime.py#L174-L203)专门检查这种情况。分类表明材料如何产生，不能代替对内容真假的判断。

[记忆服务](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/memory/service.py#L805-L853)维护文档、索引、代次和隐私版本。模型上下文使用的版本会参与[有效性检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/memory/service.py#L1028-L1052)。[撤销期间的迟到结果测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_memory_runtime.py#L318-L355)模拟生成途中撤销记忆，旧回答没有出现在最终条目中，新的上下文产生了另一条回答。

这里保护的是后续使用和结果提交。已发到服务端的数据无法靠删除本地索引收回。讨论产品隐私时必须把这两件事分开。

**动手题。** 把示例中的 `17 passed` 换成“工单 317 已关闭”。如果这句话来自历史聊天、提交请求的响应、或工单系统重新查询的结果，可信度怎样排序？我会优先检查同一工单最新的查询结果，保留提交响应解释过程，聊天只作为线索。若查询已过时或查错了项目，就应降低结论强度。

---

[上一篇 04 · 128,000 个 token，到底还能放多少代码？](04-context.md)　·　[专栏目录](../README.md)　·　[下一篇 06 · 工具调用从一个名字变成一次真实动作](06-tools.md)
