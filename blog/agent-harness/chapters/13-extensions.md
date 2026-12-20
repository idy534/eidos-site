# Skill、插件、MCP 和 Hook，分别在扩展什么？

假设团队希望 Agent 能整理一次发布报告。操作规程里写“对照上次版本，列出破坏性变更”。另一个系统保存工单。发布前还要检查是否经过审查。

很多接入方案会从“做个插件”开始。更好的起点是先画出四条线，弄清谁提供知识，谁拥有执行能力，谁能修改原请求，谁负责装载和撤销。

![技能给出方法，MCP 提供外部能力，Hook 介入生命周期，插件负责组织来源。](../figures/13-extension.svg)

| 机制 | 发布报告例子 | 优先查的边界 |
|---|---|---|
| Skill，按需加载的技能 | 说明如何分类变更，可能附带脚本和模板 | 来源、版本、何时可读脚本 |
| MCP，模型上下文协议 | 向工单服务发现工具并请求查询 | 服务身份、工具定义、实际副作用 |
| Hook，生命周期回调 | 在工具执行前检查操作，执行后补充反馈 | 可改什么、失败有什么含义、能否撤销 |
| Plugin，扩展包 | 一起分发技能、服务配置或 Hook | 安装、启用、信任和版本生命周期 |

这四项可以组合。把规程写进 Skill，仍需给查询工具定义参数。把工具打进扩展包，也没有自动取得用户许可。

## Skill 有目录、正文和运行条件

[SkillCatalog](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/skills.py#L298-L339)构造包含限定标识、描述和来源版本等信息的目录。模型可以先看目录，再决定读哪些材料。目录有几十条不等于每次请求都要塞进几十份完整正文。

[SkillAccess](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/skill_access.py#L89-L143)区分显式激活和模型读取等来源，按当前快照查找限定标识并检查可信根。其[根目录核对逻辑](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/skill_access.py#L236-L296)进一步说明，仅有一句“请按这项技能执行”不足以证明磁盘上哪个目录可以被当作技能资源。

[激活测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_skill_access.py#L64-L93)检查了材料从哪个位置取得。[后续 Run 测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_phase4a_tool_context.py#L256-L291)检查上一轮选择不会无条件带到下一轮。跨任务保留技能使用习惯和跨任务保留执行权限是两件不同的事。

实践中，发布规程可以要求“生成版本说明前先列出所有公开接口变更”。如果规程附带生成脚本，运行脚本还要经过 Shell 的执行策略。一个团队分享写作方法，并不等于愿意让所有脚本自动运行。

## MCP 连接和工具调用有两个生命周期

[连接对象](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/mcp.py#L188-L250)负责启动、检查工作区和接收调用。[异步调用和刷新工具列表](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/mcp.py#L526-L554)是另一个边界。服务已经连上，只说明有了通信通道。当前 Step 是否看得到某个工具，仍由运行时的注册与激活策略决定。

Eidos 把一种普通的 MCP 工具表示为 `mcp__服务标识__工具名`，给它绑定插件来源、服务标识、版本和工具定义。[工具注册](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/mcp.py#L1124-L1168)把副作用类别标为 `external`。这段源码还有一处特别值得看。

在没有本地显式分类覆盖时，服务端给出的只读提示可以影响 `approvalRequired`。内置浏览器工具有自己的分类。读到这里还不能下结论，必须去看[真正的调用分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L1793-L1873)。

- 已有本轮授权、符合相应条件的工具可以走已授权路径。浏览器会话授权另有处理。
- 需要审批或有待处理审批时，程序进入相应授权流程。
- 其余只读路径仍通过副作用执行方法，前提里记录 `mcp_read_only`。少一次人工询问并不意味着没有执行记录。

这套设计的收益是减少对已审阅服务的重复确认。代价是部分策略依赖工具定义的准确性。服务端自报“只读”说明它如何描述自己，无法独立保证远端实现不会记日志、扣配额或改变业务数据。

**我会给高影响连接器加一层本地分类。** 例如仅允许已审核的“读工单”复用本轮授权。创建或关闭工单单独处理，工具定义改变时重新核对。验收时用本地替身提供同名不同版本，确认旧授权没有覆盖新定义。这是接入建议，现有实现是否存在这类故障需要另测。

## Hook 能改参数，那最终检查谁负责

假设一个前置 Hook 把报告路径从 `report.md` 改到 `out/report.md`。旧参数合法，并不保证新参数同样合法。更关键的是，用户应该知道实际执行的操作。

[ToolExecutionController](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L511-L560)在相应条件下发出 `PreToolUse`。它处理停止、拒绝和改写。改写后重新生成调用计划，保存原始载荷，Shell 的命令或工作目录变化还有专门的展示处理。[执行入口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_execution.py#L605-L648)继续对实际调用做校验。要注意这条前置分支明确排除了 `write_stdin` 和 `control_shell`。因此，不应把某个 Hook 当成能覆盖所有交互动作的唯一保护层。

工具执行完以后，反馈和事实也要分开。[PostToolUse 测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_codex_hooks.py#L169-L181)让 Hook 对一次读取提出异议。规范结果仍然记录实际发生的读取，给模型的投影可以包含额外反馈。这样未来调试时，读者仍能区分工具返回和审查意见。

Hook 本身还可能启动程序。进程重启时，[恢复逻辑](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/recovery.py#L79-L95)把遗留的 `intent` 或 `running` 调用标为 `unknown`。盲目重放可能再做一次外部动作。[对应测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_codex_hooks.py#L247-L278)从失败侧检查这一点。

## 冻结版本和允许撤销必须同时成立

[插件导入](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/plugins.py#L59-L103)会核对同一个插件版本对应的内容。已创建的 Run 使用其快照，[活动引用测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_plugins.py#L254-L284)验证仍被使用的资源不会被提前清掉。另一边，[Hook 来源检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/extensions/hook_sources.py#L57-L83)核对受信内容，[撤销测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_codex_hooks.py#L184-L193)验证旧快照不能继续发起新的已撤销调用。

这两条要求并不冲突。冻结版本是为了让“这次运行当时拿到了什么”可以追溯。撤销检查是为了确定“它现在还可不可以启动下一次动作”。如果把一次加载成功当作永久许可，撤销就只剩界面效果。

## 对照 DeepSeek Harness 的策略接入点

DeepSeek Harness 在 [ToolExecutionPipeline.prepare](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/core/tools/src/pipeline.ts#L191-L229)中先处理取消，再把 `tools/pre-execute` 交给可扩展策略。如果需要询问，就收集结果。即使策略给出允许，仍然要检查工具守卫。它的 [mountPreset](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/preset/agent-preset-registry/src/mount.ts#L203-L216)在装载时还检查失败项和越出预期隔离范围的服务。

这段代码适合和 Eidos 的参数改写分支一起看。扩展点可以让团队加入自己的流程，最终约束仍需由可信执行路径维护。我的取舍是把“报告模板怎么排版”留给扩展，把“实际目标是否有权限、撤销是否生效、失败是否未知”留给可统一检查的运行时。

**动手审查。** 拿一项自己的扩展，依次写出安装后、未启用、已激活、定义更新、撤销和重启六种情况下，模型能看到什么、能实际做什么。只要有一格答不出，就已经找到值得补的测试。

---

[上一篇 12 · 计划可以改，目标可以续。谁有权宣布结束？](12-goals.md)　·　[专栏目录](../README.md)　·　[下一篇 14 · 两个 Agent 各自改对了，为什么合起来还会错？](14-agents.md)
