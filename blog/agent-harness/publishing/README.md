# 编辑与重新排版

这套工具适用于《一行补丁之后》当前的 19 篇结构。正文、图、实验数据和排版脚本都可以直接在本地维护。初次配置依赖可能需要联网，生成过程本身不访问仓库或在线服务。任何已有目录都会被拒绝，原稿和已有阅读版保持原样。

## 生成一个新版本

在专栏根目录打开终端，任选一条命令。下列命令使用 uv 和 Python 3.12，输出目录必须在专栏目录之外，且尚未存在。

```sh
uv run --no-project --python 3.12 --with beautifulsoup4==4.15.0 --with markdown-it-py==4.4.0 python publishing/rebuild.py --output ../Harness-HTML
```

如果要同时生成 A4 版，请在装有 Google Chrome 的 macOS 上运行下面这条。生成器会在临时目录里排版，检查分页，把内链改成实际页码，放入书签和离线附件。

```sh
uv run --no-project --python 3.12 --with-requirements publishing/requirements.txt python publishing/rebuild.py --output ../Harness-Print --pdf
```

脚本默认使用系统应用目录中的 Google Chrome。其他安装位置可以先把 `CHROME` 设为可执行文件的绝对路径。更换系统、字体或浏览器可能改变换行和页数。打开新 PDF 时，建议先查看目录、跨页长表和最后一页。用支持附件的 PDF 阅读器保存 `experiments.zip`，也能从中取回 Markdown、网页和排版程序。

## 改动哪一处

| 内容 | 文件 | 编辑时要留意什么 |
|---|---|---|
| 文章 | `chapters/01-*.md` 到 `19-*.md` | 首行为一级标题。每篇最末的分隔线及前后篇导航只用于 Markdown。改标题时也要调整相邻两篇和总目录的链接文字 |
| 图 | `figures/*.svg` | 每张图单列一段，替代文字同时用作图注。保留 SVG 的 viewBox |
| 附录 | `LABS.md`、`GUIDE.md`、`PRACTICE.md` | 自测区按三级标题、问题段落、三项列表和答案首部的题号与字母匹配。更换题目时一起调整答案 |
| 原始证据 | `labs/`、`evidence/` | 网页会内嵌这两个目录的程序和记录。请只保留有意提供给读者的文件。变更字段时同步检查 `reader.js` 中的回放逻辑 |
| 网页 | `publishing/build_reader.py`、`reader.css`、`reader.js` | 首页、短标题、四辑分组、题目交互和实验插入点分别取自这里。总目录说明和首页文案需要分别维护 |
| 打印 | `publishing/book.py`、`book.css`、`book.js` | 封面、目录、资料索引、分页和 PDF 附件。若增加篇目，同时更新分组、编号、导航和排版入口 |

## 证据怎样保持同步

生成器从 Markdown 重新提取固定版本的 GitHub 行号链接，写入新目录的 `evidence/sources.csv`。它只核对版本清单和行号格式，无法代替读源码、检查行范围或重跑实验。换代码版本时先确认文章里的描述是否仍然成立，再更新链接和记录。可从新专栏目录运行下面的命令复查本地已有的 Git 对象。

```sh
python3 labs/verify_sources.py --E /path/to/Eidos
python3 -B labs/test_mini_harness.py -v
```

原始项目实验的完整运行条件见[实验手册](../LABS.md)。本地生成器不会替你运行任何项目代码，也不会把内容上传到外部。
