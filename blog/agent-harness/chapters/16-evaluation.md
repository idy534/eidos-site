# 评测器给了满分，为什么答案却是 142？

我把第一篇的两字节任务交给了另一个裁判。文件内容必须恰好是 `42`。这次我放入 `142`，模型按脚本说“已通过”。裁判也同意了。

算错的是谁？模型依照我安排的台词说话。程序正确执行了“包含 42”的检查。真正写错的是验收条件。它把一个等式写成了子串查询。

![同一个样例经过运行、包含检查和字节验收，得到不同结论。](../figures/16-eval.svg)

## 先给评测器写几个反例

[checks_probe.py](../labs/checks_probe.py)调用 Eidos 仓库中的 [run_eval_case](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/runner.py#L126-L207)。运行器创建临时目录，放入夹具文件，使用脚本模型执行一轮，再检查 Run 和材料。前四组启用 `answerContains=["已通过"]` 与 `fileContains={"answer.txt":"42"}`。脚本只回答文字，没有发起工具调用，文件保持初始化的内容。

| 文件内容 | 脚本答复 | 基础判分 | 严格的文件条件 | 这组说明什么 |
|---|---|---|---|---|
| `42` | 已通过 | 通过 | 满足 | 正常对照 |
| `142` | 已通过 | 通过 | 不满足 | 子串接受了多余内容 |
| `24` | 已通过 | 未通过 | 不满足 | 缺少片段确实能被发现 |
| `42` | 不能说已通过 | 通过 | 满足 | 包含关键词不能判断肯定或否定 |
| 无 | 已通过 | 通过 | 不满足 | 这一行只配置了下文的标记字段 |

最后一行是另一个独立问题。[EvalGraders](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/runner.py#L54-L69)接受名为 `fileAssertions` 的字符串列表。为避免假设它支持某种表达式语言，我只放了一条醒目的哨兵字符串，未配置其他判分器。所引[实际判分循环](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/runner.py#L172-L205)检查 Run、`answer_contains` 和 `file_contains`，没有消费这个字段。结果记录为通过。

[原始输出](../evidence/checks.json)里可以复核每行失败原因。这个结论严格限于 `eval/runner.py` 的这条路径。它没有说明整个项目的评测都只看字符串，也不说明既有题库已经依赖这个未消费字段。值得补的保护是拒绝不支持的非空配置，或实现它并给每条断言返回执行记录。

## 同一个仓库里还有另外两种裁判

**代码补丁判分。** [grading.mjs](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/lib/grading.mjs#L107-L148)在工作副本里应用候选修改，按配置加入隐藏测试或测试补丁，按组执行并读取 XML。它检查实际记录的测试数是否足够，检查跳过、错误、失败和进程返回码，区分 `pass`、`test_fail` 和 `grader_error`。这给“只打印一行测试通过”设置了更高的举证要求。这部分是静态阅读，本次没有跑正式代码基准。

**工作流判分。** [score_case](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/workflows/scoring.py#L89-L124)把答案片段、指定工具是否成功、禁止工具是否出现等检查转换为分数。配置了评分标准时，还会尝试获得模型裁判分。证据里有错误或必要评分不可用，可能得到空分数。[报告代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/workflows/report.py#L30-L52)单独展示未判分，并允许用后续有效记录补齐空缺。

这两套机制的目标不同。隐藏回归测试适合能验证执行语义的代码题。工作流证据适合核对工具选择、先后关系和答复。对“禁止上传”这类硬约束，我会把违规设成一票否决，单独报告，避免被其他软分平均掉。这是评测设计建议。

## 一个容易被 CI 漏掉的字段

如果你在自动化里使用 `eidos exec`，请同时看退出码和结构化结果。[退出码计算](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_cli/exec_command.py#L410-L431)在正常收尾且状态为 `succeeded` 时返回 [OK，即 0](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_cli/errors.py#L7-L17)。[结构化结果](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_cli/exec_command.py#L433-L468)另算 `uncertainEffects`。下面是同一个探针调用真实的 `ExecController._finish` 和 JSON 输出器得到的结果。输入 Run 状态由脚本构造，宿主用替身表示正常关闭。

| 输入状态 | 待核对 | 退出码 | `uncertainEffects` |
|---|---|---:|---|
| succeeded | 否 | 0 | false |
| succeeded | 是 | 0 | true |
| interrupted | 是 | 6 | true |

“成功且带未决影响”也出现在[本机 SSH 断线测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_remote_connections.py#L464-L497)。不过这里的 CLI 表是投影层对照，两者独立验证，未把同一次 SSH 操作从 CLI 到远端全程联测。

下面是一个交付流水线可以使用的**教学判定**。其中 `acceptance` 来自外部验收器，Eidos 没有自动给上表添加它。缺字段时不放行。

```python
def may_deliver(result, acceptance):
    return (
        result.get("status") == "succeeded"
        and result.get("exitCode") == 0
        and result.get("uncertainEffects") is False
        and acceptance == "passed"
    )
```

需要人判断的设计稿可以进入人工审阅。若任务本来只要求诊断，存在未决影响的说明本身也可能是正确交付物。因此，上面这个判定适合“无需人再检查即可交付”的自动流程，不能机械套用到所有对话。

## 如何把一次失败定位到正确的层

Eidos 的追踪代码提供 [Run 与模型尝试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/telemetry/tracing.py#L112-L163)、[工具调用与结束状态](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/telemetry/tracing.py#L242-L275)等 span。一个 span 代表一段有开始和结束的工作。排查时先对齐 Run、Step、尝试、工具记录，再找最先偏离预期的边界。接入这些埋点与实际有收集服务接收是两件事，本次没有验证线上追踪服务。

| 症状 | 第一个检查点 | 可以进一步定位的证据 |
|---|---|---|
| 没看到应该调用的工具 | 当次实际工具集 | 是否被延迟、未激活、被允许列表排除 |
| 曾答对，长对话后改错 | 冻结的上下文快照 | 规则、压缩、旧结果引用、记忆撤销 |
| 返回成功但无文件 | 实际写入路径与产物 | 工作树是否选错，是否只有模型文字 |
| 任务看似失败，服务却有记录 | 已知动作与未知结果 | 意图、工具尝试、远端回执、恢复事件 |
| 得分缺失 | 裁判输入与运行状态 | 证据缺失、执行错误、裁判不可用、关停不完整 |

[工作流证据读取](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/eval/workflows/evidence.py#L24-L66)也展示了如何按 Run 筛选记录，避免把同一会话其他回合的成功答案错算进来。真实项目里优先保留定位所需的标识、状态和少量脱敏片段。不要为了追踪方便，把所有提示、文件内容和模型响应无差别导出。

## 我会怎样比较两个 Harness

下面是一份可以实际填写的[配对评测记录表](../evidence/paired-eval.csv)。文件只有字段，没有伪造成绩。

1. **先固定题与验收器。** 从未参与调试的任务中分出代码修改、跨仓兼容和长任务中断三类。每题准备通过样例、失败样例和判分器自身异常样例。管理员提前封存验收条件。
2. **把可比因素固定下来。** 同一初始工作区、模型版本、允许工具、权限、网络、输出和时间预算。某产品不能使用相同模型时，单列成端到端产品比较。不要把模型差异算到 Harness 上。
3. **每题成对运行。** 隔离工作区，随机交换先后顺序，记录人工介入，重复时保留全部尝试。盲审材料不包含产品标识。失败后只补跑某一方的最好成绩会破坏可比性。
4. **列出四格结果。** 双方都通过、只有 A 通过、只有 B 通过、双方都失败。未成对判分的单列。观察分歧题的原始轨迹，比单看均分更容易发现机制差异。
5. **同时报安全与成本。** 报告未授权动作、重复外部动作、错误报完成、人工干预、端到端耗时和用量。另列判分覆盖率，写明计量单位、超时和重试怎样计算。

举个纯算例。计划 20 题，18 题有分，14 题通过。已判分通过率是 `14/18 = 77.8%`，覆盖率是 `18/20 = 90%`，已确认通过占计划数是 `14/20 = 70%`。如果两道空缺都通过，上界是 80%。这里的数字仅用于演示算法。它说明为什么一张只写 77.8% 的图容易让人误读。

**本专栏有多少运行证据？** 当前源码上三批定向 pytest 共 279 项通过，另外有七个可重复的 Eidos 本地探针。它们说明这些选定机制在给定条件下的行为。没有完整套件、线上模型盲测或完整竞品客户端实跑，由此得不出任何产品胜率。[测试选择与复跑方法](../LABS.md)

---

[上一篇 15 · 没有人守着屏幕时，谁把请求送进 Run？](15-entrances.md)　·　[专栏目录](../README.md)　·　[下一篇 17 · 同样要等人确认，四种运行时把边界放在哪里？](17-comparison.md)
