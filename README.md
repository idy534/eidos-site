# Eidos 站点

本仓库维护 Eidos 主页、技术博客与文档。应用源码保存在 [idy534/Eidos](https://github.com/idy534/Eidos)。

| 路径 | 作用 |
| --- | --- |
| [index.html](index.html) | 产品首页 |
| [blog/](blog/index.html) | 博客与专栏目录 |
| [blog/agent-harness/](blog/agent-harness/README.md) | 《一行补丁之后》全套文章、程序、图解与实验记录 |
| [guide/](guide/index.html) | 安装入口、项目说明、开发资料、实验与离线下载 |
| [assets/](assets/) | 站点样式、脚本、Eidos 标识和使用示例数据的会话截图 |
| [tools/showcase/](tools/showcase/README.md) | 重新生成首页会话截图的示例数据与截图脚本 |

## 本地查看

在仓库根目录执行下列命令，再打开 [本地首页](http://127.0.0.1:8080/)。

```sh
python3 -m http.server 8080 --bind 127.0.0.1
```

## 内容维护

新增专栏时，在 `blog/` 中建独立目录，放入自己的 `index.html`，再更新博客列表。站内链接使用相对路径，兼容项目子路径与独立域名。新增指南从 `guide/index.html` 链接。

本期专栏的正文在 [chapters](blog/agent-harness/chapters/)，实验见[复现说明](blog/agent-harness/LABS.md)。修改正文后按[排版说明](blog/agent-harness/publishing/README.md)在仓库外生成新版，检查网页与 PDF，再同步到专栏目录并重新打包 ZIP。更改篇目标题或顺序时，同时更新博客列表。

## 部署

GitHub Pages 直接发布 `main` 分支根目录，`.nojekyll` 保留静态文件。推送前检查脚本、附件和实验记录，确保不含凭据与私人数据。发布结果可在 [Pages 设置](https://github.com/idy534/eidos-site/settings/pages) 查看。
