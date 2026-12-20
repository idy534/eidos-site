# 从零写一个能在失败时说清楚发生了什么的 Harness

现在把文件缩小到两个字节，模型缩小到一个回调，工作区缩小到一个临时目录。我们要保留的是前面 18 篇一直在追的那几条关系。

运行时要先看见提议，再决定能不能做。动作前后都要留下记录。模型可以声明结束，验收器还要看看磁盘。程序在中间停下时，恢复逻辑必须有勇气说“我不知道”。

![教学程序有三个可选动作，写入经过批准和意图记录，完成声明交给另一个函数验收。](../figures/19-mini.svg)

## 先运行，再读代码

打开专栏目录，在终端执行下面两行。需要 Python 3.11 或更高版本，不需要账号、模型、Git 仓库或第三方依赖。示例只在每次新建的临时目录里写一个固定文件。

```sh
python3 labs/mini_harness.py
python3 labs/test_mini_harness.py -v
```

[完整程序](../labs/mini_harness.py) · [十四条测试](../labs/test_mini_harness.py) · [演示输出](../evidence/mini.json) · [测试记录](../evidence/mini-tests.txt)

这是我为本专栏编写的教学实现。它借鉴了 Eidos 的控制边界。它使用单进程、可信回调和固定工具集，没有生产沙箱，也不接受任意外部程序。

## 第一步，用一个函数代替模型

程序里的 `Action` 只有三个字段。`tool` 选择动作，`value` 带上内容，`key` 标识这次逻辑写入。`Lab.run` 每次把已经记录的观察传给模型。你可以在 `labs` 目录中另建一个 Python 文件，运行下面这个小模型。

```python
from mini_harness import Action, Lab

def model(history):
    if not history:
        return Action("write", "42", "w1")
    if "read 42" not in history:
        return Action("read")
    return Action("finish", "done")

lab = Lab()
try:
    print(lab.run(model, approve=lambda action: True))
finally:
    lab.close()
```

它先请求写入，再读取实际内容，看到 `read 42` 才停止。模型只有一个回调，仍然能测试“第二次输入是否真的包含第一次工具的观察”。这与[第 2 篇的多次采样](02-loop.md)是同一个问题。练习示例默认同意固定的本地写入，生产系统应使用实际权限服务。

## 第二步，先写拒绝测试

把上面的批准函数改成 `lambda action: False`。正常结果是 `denied`，`calls` 为空，文件不存在。再把工具名换成未注册的名字。测试会把一个调用后必定失败的函数传给审批回调，检查非法提议在请求审批前就被拦下。

这一招可以推广。若要证明某段代码不该执行，把它换成一旦进入就报错的替身。仅检查最后一条提示，无法排除“已经做了再说失败”。

## 第三步，让业务记录和事件一起提交

`Lab.run` 先在事务里插入 `calls` 和 `events`，事务正常退出后才写入 `answer.txt`。下面是主程序中的关键顺序。

```python
with self.db:
    self.db.execute("INSERT INTO calls VALUES (?, ?, 'intent')",
                    (action.key, action.value))
    self.note("intent " + action.key)
if cut == "before":
    raise PowerCut
self.target.write_bytes(action.value.encode())
if cut == "after":
    raise PowerCut
```

`test_failed_event_rolls_back_intent` 故意让 `note` 抛出存储异常。此时既不能查到已提交的意图，也不能在磁盘上找到输出文件。可以把写文件这一行临时挪到事务前，在练习副本里重新执行测试。你会看到为什么一个看似无关的重排能破坏“不留半套记录”的约束。

本程序里的 `events` 是本地观察表。它没有发件箱、发送线程和确认回调。若要练习跨边界投递，继续做[第 10 篇](10-events.md)的通知实验。

## 第四步，先校验写入，再校验目标

程序中有两个十分相似的比较。

```python
# 工具核对自己有没有写对刚才收到的内容
self.target.read_bytes() == action.value.encode()

# 任务核对产物是否满足用户最初的要求
self.target.read_bytes() == b"42"
```

把 `write` 的值换成 `24`。写入工具完全可能正确地执行一个错误提议。`calls["w1"]` 的状态是 `written`，`accepted` 却是 `false`。这就是为什么生产系统需要独立的后置条件。

有个容易忽略的细节。上面依赖 `read 42` 才结束的小模型如果写成 `24`，会一直要求读取。它最终会耗尽步数。内置 `demo` 用的是固定脚本，会在读取后直接声明完成，所以能展示“正常结束但验收失败”。改变模型的停止逻辑，最终停下来的原因也会改变。

## 第五步，把状态丢给恢复程序

演示输出中有五组结果。这里把字段名翻成人话。

| 用例 | 运行状态 | 磁盘 | 业务验收 | 未完成写入 |
|---|---|---|---|---|
| 正确 | succeeded | 42 | 通过 | 无 |
| 错误内容 | succeeded | 24 | 失败 | 无 |
| 拒绝 | denied | 无 | 未验收 | 无 |
| 落意图后中断 | interrupted | 无 | 未验收 | unknown |
| 写文件后中断 | interrupted | 42 | 未验收 | unknown |

教学程序用异常模拟中断，然后重新打开数据库。即使最后一行已经有正确的 `42`，`reopen` 也不会偷偷把它判成已完成。它只知道“记录了意图却没有结果”。同一动作的业务编号被重新使用时，只有内容一致、上次已有明确写入结果，才复用记录。相同编号搭配不同内容会返回 `conflict`。

复用的是上一次操作的历史结果。当下文件是否仍正确，结算时还要独立核对。若想观察真正跳过 Python 清理过程的退出，请改跑[Eidos 进程故障实验](09-recovery.md)。

## 第六步，处理迟到的回答

看 `test_late_reply_loses_to_cancel`。模型在返回一条写入提议之前，将任务改成已取消。引擎在拿到模型响应后再次读取状态，发现旧回答失去了执行资格。还有一条测试把同样的取消插进审批回调。批准虽然返回真，写入仍然不会发生。

这两个测试是确定性的顺序模拟。它们不会制造真正的多线程并发。生产代码还要考虑检查之后、实际动作之前的竞争，以及动作已经开始后如何回收资源。可以对照 [Eidos 的取消路径](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/runtime/supervisor.py#L418-L463)和[最终提交检查](https://github.com/idy534/Eidos/blob/bfe5ceb289be3c393384263a6589848a4d6bf228/runtime/eidos_runtime/db/repositories/execution.py#L1625-L1676)。

## 给自己留三次升级

1. **给 `unknown` 增加只读核对。** 分别处理目标不存在、内容吻合、内容不符。返回“目前观察到什么”，不要猜测是谁写入。给三种情况分别补测试。
2. **给事件表增加发件箱。** 让接收函数已返回、发送标记却没有提交。重新打开时允许再次投递，接收端按稳定事件编号处理重复。断言发出的通知可以有两次，计数只增加一次。
3. **加入两个工作区。** 每个根独立标记共享与隔离，故意让第二个目录恢复失败。你能否让界面显示部分恢复，同时保留第一份已经验证的结果？

当你能指出一条结论来自哪次观察、它覆盖哪个版本、什么变化会让它失效，你就可以从“让模型调到一个工具”继续走向“让用户放心把任务交给程序”。带着这三个问题，试试[十道现场判断题](../PRACTICE.md)，最后再给教学程序加一个会被他人改写的文件。

---

[上一篇 18 · 如果只让 Eidos 再做三件事](18-roadmap.md)　·　[专栏目录](../README.md)
