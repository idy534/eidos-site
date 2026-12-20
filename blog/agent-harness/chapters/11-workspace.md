# 回到上一轮，哪些东西真的回去了？

我给一个临时项目加了两个 Git 仓库。`api` 是主根，`web` 是另一个仓库。我让 Eidos 为这次会话创建独立工作树，在两个可见目录里都把版本号改成 `v2`，再把会话回退到修改前的检查点。

如果你预期两个文件都会变回 `v1`，下面的结果值得细看。

![两个仓库只有一个独立工作树。检查点恢复 API 目录，保留共享 web 目录中的修改。](../figures/11-roots.svg)

## 三个文件，两种归属

| 实际文件 | 建立检查点时 | 实验写入后 | 回退完成后 |
|---|---|---|---|
| 原始 `api/version.txt` | v1 | v1 | v1 |
| 托管工作树的 `api/version.txt` | v1 | v2 | v1 |
| 共享 `web/version.txt` | v1 | v2 | **v2** |

[复现脚本](../labs/roots_probe.py) · [实测记录](../evidence/roots.json)

实验调用真实的项目创建、托管工作树、检查点保存和回退接口。两个版本文件由实验夹具直接写入，模型只给一条固定文字答复来结束 Run。因此这次测到的是根目录映射与恢复覆盖范围，没有测试模型写入授权。运行中的第一次回退得到了 `SESSION_ACTIVE`。结束后再次调用，出现了表中的第三列结果。

根本原因可以在[会话根目录投影](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/sessions.py#L3427-L3440)里找到。属于同一来源仓库根的目录按相对位置映射进新工作树，其他根保留在原位置并被标为 `shared`。[项目测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_multi_workspace_execution.py#L799-L821)还构造了同一检出中的两个子目录、另一个链接工作树和普通目录。只看“它们都属于一个项目”无法判断哪些已经隔离。

如果 API 和前端必须同步升级，主仓库恢复成功后仍然可能出现版本错配。**“回退成功”的含义必须带上作用范围。** 这比在界面上多一个恢复按钮重要。

## 四个容易混淆的动作

| 操作 | 主要对象 | 它能帮你做什么 | 不应默认承诺 |
|---|---|---|---|
| Resume 恢复执行 | 运行记录、上下文和当前条件 | 满足条件后继续处理 | 文件自动回到旧版本 |
| Rewind 回退 | 某个工作区快照 | 把覆盖范围内的 Git 状态恢复到捕获点 | 所有聊天、外部操作和共享目录一起撤销 |
| Fork 分叉 | 选定回答以前的历史 | 新建可独立延续的对话分支 | 磁盘恰好还原到那条回答产生的时刻 |
| Worktree 工作树 | 某个 Git 检出的文件与索引 | 给并行开发分出独立文件空间 | 进程、网络、凭据、外部仓库都隔离 |

Git 工作树解决文件互相覆盖的一类问题。操作系统沙箱解决进程可以接触什么。它们可以组合，不能互相代替。

## 检查点如何进入执行路径

从 [RuntimeServer 配置](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/protocol/server.py#L2577-L2584)顺着 [Supervisor 传参](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L1104-L1126)，可以走到 [RuntimeEngine.run](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/engine.py#L189-L204)。引擎开始时，如果装配了捕获回调，就尝试执行。直接在测试中构造一个没有回调的引擎，不能验证整条路径已连接。

[CheckpointApplication](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/checkpoints.py#L54-L126)读取 Run 与会话，区分托管工作树和本地 Git 项目。缺少服务、缺少合适的仓库信息或捕获失败，都可能得不到检查点。失败会走跳过路径。一个成功的 Run 不能证明它一定有可回退的备份。[非 Git 测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_checkpoints.py#L166-L196)覆盖了这种边界。

只保存 `HEAD` 还不够。假设你在 Agent 开始前已经改了一个跟踪文件，另有一个没加入 Git 的便签。回到干净提交会把你的原有工作也弄丢。[快照服务](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/worktree_snapshots.py#L107-L182)记录来源状态与补丁材料。[本地恢复测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_checkpoints.py#L39-L100)在捕获前就准备了未提交改动和未跟踪文件，捕获后又修改、删除、新增并创建提交。恢复断言检查了原始内容、原来的未跟踪文件以及后来增加的文件是否消失。

## 回退是有破坏性的写入

[回退入口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/checkpoints.py#L173-L239)检查会话是否活跃、检查点归属、快照是否存在和可验证，再调用对应恢复方法。[Git 后端](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/git/backend.py#L523-L535)会重置、清理并应用保存下来的工作区与暂存补丁。后来新增的内容可能被移走。请只用本专栏创建的临时仓库做实验。

还有一处值得评审的差异。[托管路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/git/manager.py#L270-L296)恢复后重新读取状态，比较 HEAD 和预期工作区指纹。[本地入口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/checkpoints.py#L229-L239)在这个调用层显式比较的是 HEAD。仅凭两处检查的差异，不能断言本地恢复必然出错。它提示我们补一条更强的测试，故意让 HEAD 正确、暂存区或未跟踪文件不正确，看最终接口是否仍然报告成功。

当快照涉及脏子模块时，[捕获代码](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/git/backend.py#L542-L558)还有明确的不支持分支。讨论支持范围时，应该拿子模块、忽略文件和共享根分别验证。不能把一次普通文本恢复外推到所有仓库形态。

## 选中了旧回答，为什么新会话里却有新代码

[分叉入口](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/session_fork.py#L57-L114)先确定历史切点和目标类型。对托管会话，新分支不能直接借用原来的托管工作树。[继承历史测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_session_conversation_fork.py#L230-L260)检查新会话的 `runs` 和 `items` 起初为空，继承内容放在 `inheritedHistory`。原会话删除后这段历史仍可读。新会话不会把每条旧工具记录变成待执行命令。

独立文件环境是另一条线。[创建分叉工作树](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/application/session_fork.py#L181-L236)在准备操作时保存或复用源工作区快照。[测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_session_fork_application.py#L130-L176)直接检查了当前修改如何进入新工作树。由此可以看出，选择旧回答决定了对话的时间切点，复制当前文件决定了代码的时间切点。它们可能相隔很多次修改。

## 如果要做跨仓原子回退

我不建议把多个仓库的一系列恢复动作称为单次原子操作。更可验证的改法是按根列账。

1. 捕获时记录每个根是否隔离、是否有快照、是否支持恢复。共享但无快照的根必须明确列出。
2. 恢复前先预览各根将受影响的修改，检测相对捕获点的新工作，并给用户保留恢复前副本。
3. 逐根恢复并分别核对 HEAD、暂存状态和文件。第一个成功、第二个失败时报告部分完成，保留继续核对和补偿的材料。
4. 外部副作用另列。即使两个 Git 仓库都恢复了，已发送的通知也不会自动撤回。

**验收题。** 让 `api` 和 `web` 共享一条接口约定。执行本篇实验后再跑接口契约检查。应该允许系统如实报告“api 已恢复，web 保留修改，契约待验”。如果它只给出一句“全部撤销”，这组实验已经足以反驳。

---

[上一篇 10 · 一次提交，两次通知。到底重复了什么？](10-events.md)　·　[专栏目录](../README.md)　·　[下一篇 12 · 计划可以改，目标可以续。谁有权宣布结束？](12-goals.md)
