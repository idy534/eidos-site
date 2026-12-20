# 点了同意，进程究竟能做什么？

一个项目需要生成报告。用户愿意让 Agent 写入某个输出目录。过了半分钟，目录还是同一个名字，实际指向却已经变了。那次批准还有效吗？

Eidos 有一条专门的[路径身份测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_permission_path_identity.py#L66-L88)。原有目录授权最初有效。测试在临时目录中改变目标后，旧授权再次物化会报错，读取当前授权时也会丢弃失效项。这个测试很适合用来解释权限系统中最容易混淆的三个动作。

![策略允许、审批决定、操作系统执行约束是三个不同问题。远端使用独立的权限边界。](../figures/07-permission.svg)

## 第一层，把“同意”翻译成有范围的决定

**策略评估**处理当前请求还缺什么权限。**审批**记录是否同意补充这些权限。**沙箱**在进程实际运行时约束它能触及的资源。一张批准卡片可以清楚表达选择，但它自己不能限制进程。

看 [PermissionPolicyEvaluator](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/permission_policy.py#L37-L124) 时，先记下四份输入。基础权限、已有授权、本次申请，以及是否要求脱离沙箱运行。路径还要区分读和写、单个位置和递归范围、普通目录和受保护目录。

这里有个产品文案经常说错的地方。当前默认 Shell 策略把受保护范围外的普通宿主机读取视为已有能力。[普通读取测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_permission_policy.py#L61-L96)也验证了保护范围需要另行处理。因此，不能把“默认只允许在工作区写”简化成“只看得见工作区”。具体能否读取某个文件还受实际操作系统、有效策略和账号权限限制。

[materialize_effective_profile](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/sandbox/permissions.py#L459-L525)把权限条目落实到规范路径和实际环境。前面的目录例子说明，授权要尽量靠近使用时刻重新核对。[current_grants](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/sandbox/permissions.py#L87-L118)处理已经不再有效的授权。它能减少沿用陈旧授权的风险，单个测试无法覆盖所有文件系统竞争。

## 第二层，人到底确认了哪件事

[工具编排器构造的审批材料](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_orchestrator.py#L279-L342)里有环境身份、工具调用、请求内容、工作目录、超时、工作区身份、权限范围、沙箱类型和尝试序号等。看两个例子就知道这些字段为什么值得保留。

| 表面上都在做同一件事 | 发生了什么变化 | 为什么需要重新判定 |
|---|---|---|
| 运行相同的测试命令 | 工作目录切到另一个仓库 | 实际加载的代码和配置可能不同 |
| 再试一次生成报告 | 从受约束执行改为无沙箱执行 | 进程能触及的资源发生变化 |

[审批模式](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/domain/approval_policy.py#L9-L30)有手动、自动审查和完全访问。读 [ApprovalCoordinator.request](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/approval.py#L115-L151) 要注意分支顺序。完全访问模式在检查取消后直接返回批准。其他模式才会继续处理需要人工确认的请求。[自动审查和人工分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/approval.py#L227-L359)还区分了审查明确拒绝、需要用户决定、审查不可用等结果。把“启用自动审查”等同于“无需人参与”会遗漏这些路径。

人工批准也有范围。针对工作区外的写入，[文件处理器](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L494-L526)对可授予本次 Run 的请求附加条件，例如已有文件、受控的执行环境和手动模式。目标还不存在时，系统可能需要在上级目录操作。把一次新建文件的请求变成整个目录在整轮任务内可写，会扩大权限。

## 第三层，进程最终带着什么策略启动

[Shell 启动准备](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/sandbox/shell.py#L412-L468)处理工作目录和沙箱执行材料。macOS 分支可以看到 [Seatbelt 策略编译](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/sandbox/seatbelt_policy.py#L182-L214)，Windows 分支可以看到 [MXC 文件系统与网络策略](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/sandbox/mxc_policy.py#L103-L136)。两者的实现和启动前提不同。本次只在 macOS 进行定向运行，Windows 部分来自源代码和有替身的分支测试。

`ToolOrchestrator` 给出了一个很好的反例。命令失败，不一定说明权限不够。

| 第一次发生什么 | 所引编排器怎样处理 |
|---|---|
| 普通非零退出，没有结构化沙箱拒绝 | 返回结果，不因此升级 |
| 网络拒绝，或本次是 Windows MXC | 不进入这里的无沙箱重试分支 |
| 可升级的结构化拒绝，且策略允许 | 构造第 2 次尝试并重新请求批准 |
| 人拒绝，或批准后发生取消 | 不启动第 2 次尝试 |
| 第 2 次仍被拒绝 | 返回结果，不在这个编排器中发起第 3 次 |

[第一次判定和重试路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_orchestrator.py#L148-L249) · [额外保护条件](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/sandbox/permissions.py#L578-L586) · [覆盖退出、拒绝、重试的测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_tool_orchestrator.py#L129-L241) · [取消和次数上限](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_tool_orchestrator.py#L342-L379)

这里有一个后续审查问题。某个长命令在遇到权限拒绝前，前半段可能已经产生效果。即使用户愿意扩大权限，也要先判断重复执行前半段是否安全。所引分支列出了拒绝类别等条件，单凭这些条件推不出任意命令都适合重跑。建议为“前半段已经写入，后半段才遇到拒绝”专门设计故障夹具，分别断言用户看到的已知影响、未知项和第二次执行的调用次数。

## 成熟实现如何表达同一个问题

**Codex** 在 [工具编排器](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/orchestrator.rs#L383-L452)中识别结构化沙箱拒绝和受管网络请求，随后[区分初次批准来源和重试范围](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/tools/orchestrator.rs#L464-L534)。自动审查者同意过的动作，不能直接推出更大权限也被同意。值得参考的是它保留了网络目标与批准来源两个维度。

**Anthropic Sandbox Runtime** 的 [网络配置读取](https://github.com/anthropics/sandbox-runtime/blob/49abe53d05cc28c6de5cf9d556aa397598608ffd/src/sandbox/sandbox-manager.ts#L2587-L2605)刻意保留“没有设置允许列表”和“显式空列表”的差别，后者可以表达默认全拒或仅询问。[平台封装](https://github.com/anthropics/sandbox-runtime/blob/49abe53d05cc28c6de5cf9d556aa397598608ffd/src/sandbox/sandbox-manager.ts#L3081-L3136)再把规则交给相应实现。这提醒我们，序列化时随手删掉空数组可能改变权限语义。

**Claude Agent SDK Python** 的[控制请求处理](https://github.com/anthropics/claude-agent-sdk-python/blob/a1ee24436e8d3e16ef8ae070d48df18142621372/src/claude_agent_sdk/_internal/query.py#L852-L884)把 `can_use_tool` 请求交给回调处理。它能证明宿主如何接入权限判断。仅凭 SDK 和独立沙箱库，不能还原 Claude Code 内部完整的策略顺序。这几段对照都没有执行外部产品。

## SSH 的起始目录是一项定位信息

[run_remote_shell](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L2183-L2252)把目标连接、远端目录、命令和风险信息交给授权路径。源码直接说明远端执行使用远端账号的文件和网络权限。把起始目录设置为某个项目，并不会把账号限制在那个目录里。

[本地 SSH 集成夹具](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_remote_connections.py#L51-L119)启动隔离的测试服务和临时 agent。[五组审批对照](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_remote_connections.py#L267-L325)覆盖批准、拒绝、自动审查、完全访问和批准期间移除连接。完全访问组记录到零次人工回调。移除连接组不会派发实际命令。测试还检查本地工作区没有收到本应写在远端的文件。它们在本机的回环服务上通过，没有访问生产主机。

**读者练习。** 你准备给产品写一行“安全执行”的说明。请把它改成可以测试的句子，例如“遇到网络拒绝时，这个编排器不会自动切换到无沙箱执行”。接下来再写一个断言，检查第二次尝试的数量为零。这样的说明才能随着版本演化持续核对。

---

[上一篇 06 · 工具调用从一个名字变成一次真实动作](06-tools.md)　·　[专栏目录](../README.md)　·　[下一篇 08 · 命令返回了，文件为什么还在变？](08-shell.md)
