# 实验手册与证据记录

先选一个能在你手边跑起来的实验。只装了 Python，做第一组。已有 Eidos 源码，再做第二组。想研究人工中断，做第三组。想检查压缩切点，做第四组。所有命令都在本机执行。初次安装依赖可能需要联网，实验本身不需要模型 API Key。

下文的“专栏根目录”指包含 `README.md`、`chapters`、`labs`、`evidence` 的目录。若只有单文件阅读版，可以点开脚本链接并保存文件。要一次运行整套练习，请使用专栏目录。

## A　不需要 Eidos 的最小实验

在专栏根目录运行。代码只依赖 Python 标准库，使用临时目录。已在 Python 3.12.13 运行示例，并在 3.12.13 和 3.15.1 运行 14 条测试。

```sh
python3 labs/mini_harness.py
python3 labs/test_mini_harness.py -v
```

[程序](labs/mini_harness.py) · [测试](labs/test_mini_harness.py) · [输出](evidence/mini.json) · [本机测试记录](evidence/mini-tests.txt)

从结果里找 `incorrect`，工具状态是 `written`，但验收为假。再比较 `before` 和 `after`，二者都是 `unknown`，磁盘结果不同。程序使用异常模拟中断，仅测单进程顺序。14 条测试属于教学程序，不计入 Eidos 的 279 项。

## B　七个 Eidos 实验

**环境。** 本机为 macOS 27.2.1、arm64，Eidos 锁定环境为 Python 3.12.13、pytest 8.4.2。项目代码版本见[固定提交](https://github.com/idy534/Eidos/tree/bfe5ceb289be3c393384263a6589848a4d6bf228)。终端需要能运行 Git 和 uv。下方使用 macOS 的 zsh 或兼容 shell。部分文件工具和平台夹具对其他环境有不同前提。

**准备。** 在专栏根目录记住当前位置。把第二行的路径换成含 `pyproject.toml` 和 `runtime` 的 Eidos 检出目录。检出其他版本时，运行结果可能变化。使用单独的检出可以保留你已有分支和修改。

```sh
BOOK="$PWD"
cd "/path/to/Eidos"
git rev-parse HEAD
uv run --locked python -V
```

**逐个执行。** 以下命令在 Eidos 根目录运行。脚本从本地仓库导入模块，输出写到终端。不要把专栏里的存档结果覆盖成自己刚跑的结果。

```sh
PYTHONPATH=runtime uv run --locked python "$BOOK/labs/goal_probe.py"
PYTHONPATH=runtime uv run --locked python "$BOOK/labs/trace_probe.py"
PYTHONPATH=runtime uv run --locked python "$BOOK/labs/budget_probe.py"
PYTHONPATH=runtime uv run --locked python "$BOOK/labs/crash_probe.py"
PYTHONPATH=runtime uv run --locked python "$BOOK/labs/outbox_probe.py"
PYTHONPATH=runtime uv run --locked python "$BOOK/labs/roots_probe.py"
PYTHONPATH=runtime:. uv run --locked python "$BOOK/labs/checks_probe.py"
```

| 实验与源码 | 改变的条件 | 应核对的观察 | 它没有证明什么 |
|---|---|---|---|
| [01、12　目标](labs/goal_probe.py) · [记录](evidence/goal.json) | 文件三种状态、登记顺序、后续读取、空证据 | 8 组 Run 正常结束。前 6 组目标采纳声明，后 2 组保持活跃 | 真实模型自然误报的概率 |
| [02　完整循环](labs/trace_probe.py) · [记录](evidence/trace.json) | 先读缺失文件、写补丁、再读、回答 | 4 步、3 次工具调用、2 次工具成功、1 条写意图 | 在线模型遇到错误时必然选对下一步 |
| [04　预算](labs/budget_probe.py) · [记录](evidence/budgets.json) | 窗口和输出预留 | 比对四组余量、工作集、清理与压缩阈值 | 实际供应商用量、缓存命中率 |
| [09　中断](labs/crash_probe.py) · [记录](evidence/crash.json) | 4 个退出点加 1 组正常对照 | 新进程前后比对磁盘、意图、Run、核对标志和继续时的调用数 | 机器断电、文件系统损坏、任何远端服务的恰好一次执行 |
| [10　通知](labs/outbox_probe.py) · [记录](evidence/outbox.json) | 在接收回调返回后阻止发送方记录已投递 | 1 条标题事件对应 1 次或 2 次回调 | 桌面一定会显示两次，或真实消息已重发 |
| [11　多仓](labs/roots_probe.py) · [记录](evidence/roots.json) | 主工作树与第二个共享 Git 仓库 | 活跃时拒绝回退。结束后主工作树回到 v1，共享根保留 v2 | 文件工具获批行为、任意项目的全部回退范围 |
| [16　判分](labs/checks_probe.py) · [记录](evidence/checks.json) | 精确内容与包含关系、标记字段、CLI 终态 | 5 组基础判分，3 组 CLI 投影。注意退出码 0 和未决标记同现 | 真实端到端产品分数，或所有判分器都采用同一规则 |

**实现细节。** `goal_probe` 故意提交相同的请求两次，检查是否只有一个 Run。模型名用于构造请求元数据，实际生成由 `ScriptedModel` 替代。`crash_probe` 创建独立的临时子进程，用约定退出码模拟异常退出，父进程重开状态。`roots_probe` 会初始化两个临时 Git 仓库并执行检查点回退。脚本不接受任何现有目录作为回退目标。不要把临时路径改成自己的项目。

`checks_probe` 对 CLI 的检查使用构造的 Run 状态和宿主替身，运行真实 JSON 输出器和结束逻辑。文件条件在脚本模型不调用工具、输入文件未发生变化的夹具上比较。`fileAssertions` 的哨兵只测试字段有没有被消费，不代表它支持某种断言语法。

本版整理时对上面七个实验各运行 3 次，用文件比较逐字节核对 21 份输出，均与随附 JSON 一致。这里的重复旨在排除这组夹具里的不稳定输出，不能当成 21 道独立用户任务。

## C　LangGraph 中断与恢复

这组实验单独安装依赖，不使用 Eidos 的 Python 环境。请先回到专栏根目录。若已在该目录，可以跳过第一行。

```sh
cd "$BOOK"
uv run --python 3.12 --with langgraph==1.3.5 --with langgraph-checkpoint==4.4.1 python labs/graph_probe.py
```

[实验源码](labs/graph_probe.py) · [结果](evidence/graph.json) · [对应文章](chapters/17-comparison.md)

本机在独立虚拟环境运行。`types.py`、`pregel/_loop.py`、`pregel/_retry.py` 和 `checkpoint/base/__init__.py` 已与[所引 LangGraph 代码版本](https://github.com/langchain-ai/langgraph/tree/a17c5dc0f228aeec0306ff935080b1a8479b1ea2)逐字节比对。6 组结果连续输出 3 次一致。实验用 `InMemorySaver`，同一进程内拿原线程标识恢复，模拟动作只是向列表加入元素。它验证节点重新进入语义，不涉及模型服务或外部副作用。

## D　DeepSeek Harness 的压缩切点

在专栏根目录执行。需要 Git、本地持有目标版本的 DeepSeek Harness 仓库，以及支持 `node:module` 中 `stripTypeScriptTypes` 的 Node.js。本机为 26.5.0，运行时有实验性接口提示。脚本不需要安装 npm 包。

```sh
node labs/deepseek_probe.mjs /path/to/deepseek-harness
```

[实验源码](labs/deepseek_probe.mjs) · [完整区间](evidence/cut.json) · [推导过程](chapters/05-memory.md)

脚本从[固定版本](https://github.com/deepseek-ai/deepseek-harness/tree/4b399c39a6d1479cd84ca591b4d7c88e24d38a96)读取整个[配对模块](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction/src/tool-pairing.ts#L8-L126)以及[两个选区相关函数](https://github.com/deepseek-ai/deepseek-harness/blob/4b399c39a6d1479cd84ca591b4d7c88e24d38a96/packages/compaction/compaction-basic/src/region.ts#L100-L156)，去除类型后一起加载。这里会执行指定版本的代码。实验固定了提交，不读取工作区中尚未提交的改动。六条消息只构造被读到的字段。权重是人工输入，未调用真实 TokenMeter、摘要模型或客户端。返回区间来自原函数，保留权重由脚本另外求和。

本机连续运行 3 次，输出逐字节一致。测试覆盖 7 种预算、6 个切点的配对状态，以及长度相同但序号不同的过期计量输入。观察不到完整产品在真实仓库里的压缩质量或运行成本。

## E　279 项定向测试

测试在固定版本的 Eidos 根目录分三批执行，三份记录的测试名称与所属套件组合无重复。表内统计仅来自此次选择的测试项。

| 范围 | 清单 | 结果记录 | 通过 |
|---|---|---|---:|
| 执行循环、Goal、事务、恢复、压缩、授权和相关回归 | [第一批](evidence/selection.txt) | [结果](evidence/tests.json) | 171 |
| 规则、上下文、并发、路径身份、回环 SSH、终端和工作树 | [第二批](evidence/extra-selection.txt) | [结果](evidence/extra-tests.json) | 63 |
| 扩展、团队、自动化、渠道、个人助理、CLI | [第三批](evidence/integration-selection.txt) | [结果](evidence/integration-tests.json) | 45 |

若当前终端没有设置 `BOOK`，请先按 B 组准备步骤记录专栏目录，再到 Eidos 根目录执行以下命令。`@` 后是 pytest 参数文件，包含目标文件或具体用例标识。每条命令只运行相应清单。

```sh
uv run --locked pytest -q @"$BOOK/evidence/selection.txt"
uv run --locked pytest -q @"$BOOK/evidence/extra-selection.txt"
uv run --locked pytest -q @"$BOOK/evidence/integration-selection.txt"
```

部分测试会启动临时进程、Git 仓库、终端或回环 SSH 服务。回环 SSH 使用测试生成的临时密钥与独立服务。渠道测试使用受控夹具。测试结果 JSON 从本次 pytest 的 JUnit 记录提取用例名、所属套件与结果，没有收录个人目录和环境变量。源码中作为额外阅读提到的测试只有出现在这三份记录里，才算在本次实际执行过。

## F　核对一条引用

先打开[引用索引](evidence/sources.csv)，找到篇目、锚点、仓库、文件、行号和固定版本链接。只要本地 Git 对象库含有对应提交，就能用 [verify_sources.py](labs/verify_sources.py) 离线检查。它不会切换分支，也不需要修改工作树。下例检查 Eidos，附加的 `--C` 和 `--D` 可分别指定 Codex 和 DeepSeek Harness 检出目录。其他参数见脚本的帮助信息。

```sh
python3 "$BOOK/labs/verify_sources.py" --E "$PWD"
python3 "$BOOK/labs/verify_sources.py" --help
```

脚本校验提交、文件、行范围以及链接是否还在对应文章内。它无法判断自然语言与实现逻辑是否相符。复核时从链接向上读调用者，向下读具体存储或执行动作，然后查失败分支和反例。文章里最值得仿照的例子是[第 12 篇的恢复实参核对](chapters/12-goals.md)。

本版没有运行完整 Eidos 套件、正式代码基准、真实模型或商业服务对赛、真实外部渠道发信、Windows 真机或发行版测试。遇到与本文不同的行为，先记录版本、工具、权限、工作区和输入，再决定是否构成反例。
