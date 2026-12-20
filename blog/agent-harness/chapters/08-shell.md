# 命令返回了，文件为什么还在变？

下面的命令来自一条测试的简化版本。请先猜一下，父 Shell 退出的那一刻，`late.txt` 存在吗？

```sh
(sleep 0.5 && printf late > late.txt) >/dev/null 2>&1 &
```

在一个新的临时目录里，这段命令让子进程稍后写文件，启动它的 Shell 可以先退出。重定向还让子进程不必占着原来的输出管道。只等父进程退出或只读到管道末尾，都不足以判断这次工作已稳定。

[项目里的测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_shell_background_sessions.py#L88-L102)先观察到 `executionStatus=running` 和 `backgroundProcesses=true`，继续等到最终结果，再核对文件中的文字。这条用例在本机通过。

![上层调用先返回运行中，父进程和子进程分别退出，最终结果再被消费。](../figures/08-process.svg)

## 一条 Shell 调用至少有三个时钟

**前台等多久**。`yieldTimeMs` 决定调用者这次等多久再拿到一份快照。没有显式指定等待时间、也没有主动转后台时，[默认值](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/contracts.py#L60-L67)和[执行分支](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L847-L859)分别给普通管道 120 秒、终端 10 秒。显式后台请求另有一个较短的等待上限。

**进程可以活多久**。进程可能在一次工具响应后仍在运行。会话管理器持有进程、输入输出、结束信号和归属，直到结束或被清理。检查 [ShellProcessSession](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/shell_process_manager.py#L64-L134) 和 [等待快照](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/shell_process_manager.py#L542-L649)就能看到这些事实。

**结果何时送达**。进程结束了，模型用来写回答的那次上下文，可能仍是进程结束前的版本。后台结果有没有被观察到，要看单独的交付记录。

把三个时钟压成一个 `timeout`，会引出很难排查的现象。模型在第 10 秒拿到 `running`，误以为失败，于是又启动了一次相同的构建。

## PIPE 与 PTY 是不同设备语义

PIPE 是标准输入输出管道。PTY 是伪终端，它让交互程序像连接着终端一样工作。Eidos 的 [run_shell 输入](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/contracts.py#L330-L375)默认 `tty=false`。确实需要交互时可以请求 `tty=true`，还要考虑平台和沙箱的支持。

| 操作 | 管道模式 | 伪终端模式 |
|---|---|---|
| 读取 stdout 与 stderr | 可以分开读取 | 所引终端描述符路径合并到一个输出流 |
| 发送 EOF | 可显式关闭 stdin | 不能照搬管道的单向关闭 |
| 改变显示行列 | 不适用 | 支持终端尺寸控制 |
| 等候用户输入 | 长命令等待期后可转后台 | 一般保留交互，显式要求时再转后台 |

[传输适配](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/shell_process_transport.py#L47-L88) · [控制参数](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/tools/contracts.py#L602-L627) · [实际后台决策](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/background_tasks.py#L59-L79)

读这里时容易踩到一个平台差异。当前 Windows MXC 路径对不支持的 PTY 请求有[显式拒绝](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/tool_runtime.py#L833-L846)。不能把 macOS 测试通过写成每个平台都能分配终端。

### 发送 Ctrl+C 后还要确认退出

[一条 PTY 测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_agent_pty.py#L87-L100)启动一个捕获中断信号的程序。向终端写入 Ctrl+C，输出里能看到程序处理了中断，状态仍是 `running`。显式终止后才观察到退出。另一个[管道与终端对照](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_agent_pty.py#L103-L119)检查了终端不接受 `close_stdin`，以及另一个 Run 的管理器不能靠一个会话编号接管它。

因此，记录“已发送停止请求”与“确认进程退出”时要用不同字段。发送动作成功，最多说明信号被送入了控制路径。

## 日志在滚动，如何翻页

设输出限制只有 12 字节，程序先后写出 `abcdef`、`123456`、`uvwxyz`。[ShellOutputBuffer](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/shell_output_buffer.py#L14-L65)把一部分容量留给开头，其余让给不断更新的尾部。这个纯 ASCII 例子的保留内容可以画成这样。

```text
原始字节    abcdef | 123456 | uvwxyz
保留部分    abcdef | 省略 6 | uvwxyz
            起因               最近状态
```

保留头部有助于看到启动参数或第一条错误，保留尾部有助于看到最近一次提示。代价是中间部分可能缺失，模型和读者都必须知道这一点。

活动输出的下一页还有另一种风险。第一次看时尾部在变，第二次按原来的偏移读取时，同一位置已经对应新的内容。[分页实现](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L487-L531)会核对 `outputRevision`。[测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_agent_pty.py#L278-L300)读出第一页，让进程继续输出，再带旧版本请求后续页，得到 `output_snapshot_changed`。用尾页重新读取后拿到新版本。本篇开头那个问题，也可以换成“这两页究竟是不是同一份日志”。

## 两种「后台」不能混在一起

一种是受管理的命令仍在运行，调用者决定先处理其他工作。另一种是命令主体已退出，只留下它启动的后代进程。前者可以有后台任务与退出交付，后者要继续追踪当前会话拥有的资源。[background_origin](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/background_tasks.py#L59-L90)特意把 `backgroundProcesses` 和需要核对的结果排除在常规自动转后台规则之外。

[后台仓储](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/persistence/background_tasks.py#L204-L238)记录结果是否被观察。例如主动轮询拿到了结果，就可以作为一种交付。若结果已经到达却没有交付，[最终提交](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1657-L1665)会推迟成功。[对应测试](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/tests/test_background_tasks.py#L322-L338)人为还原“输出已到、旧回答尚未看到”的数据库状态，断言原因是 `background_task`。这是定向制造的竞争窗口，并未测量它在生产中出现的频率。

Codex 的 [Unified Exec](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/unified_exec/process_manager.rs#L648-L707)也把前台等待和进程存活拆开，并提供[向既有进程写入或轮询](https://github.com/openai/codex/blob/970111f6cb62cc02fe36a82ea7d71b37a2889c97/codex-rs/core/src/unified_exec/process_manager.rs#L896-L955)的路径。两边都值得学习的设计是让模型拿到一个可继续操作的进程引用。Eidos 这组代码还展示了如何让未交付的退出结果参与最终提交。

**排障题。** 构建脚本退出码为 0，日志最后一行写着打包成功，能立刻读取最终文件吗？我会再检查生产文件的进程是否仍在运行、输出是否完整、文件是否已稳定，以及这个退出码属于启动器还是实际构建程序。只有最后一项核对正确，退出码才有我们想要的含义。

---

[上一篇 07 · 点了同意，进程究竟能做什么？](07-permissions.md)　·　[专栏目录](../README.md)　·　[下一篇 09 · 文件写完，进程消失了。重启后敢再写一次吗？](09-recovery.md)
