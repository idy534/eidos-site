# 首页会话截图

`assets/eidos-session.png` 由真实的 Eidos 渲染层生成。示例数据替代 Runtime，界面与所选版本一致。

1. 在 Eidos 仓库为要展示的版本建临时 worktree，并安装依赖。

   ```sh
   git worktree add --detach ../eidos-showcase v0.6.6
   cd ../eidos-showcase && pnpm install --frozen-lockfile
   ```

2. 把 `showcase.html` 和 `showcase.tsx` 复制到 `desktop/renderer/test/`，再启动 Vite。

   ```sh
   node node_modules/vite/bin/vite.js --config vite.config.ts --host 127.0.0.1 --port 5183 --strictPort
   ```

3. 在本目录截图。脚本使用本机的 Google Chrome，输出 2 倍图。`WIDEN` 把右侧差异面板加宽，避免代码折行。

   ```sh
   W=1440 H=900 SHELL_OPEN=1 WIDEN=200 uv run --no-project --python 3.12 --with playwright==1.66.1 python -I capture.py eidos-session.png
   ```

4. 把结果放进 `assets/`，并生成 1440 宽的小图。

   ```sh
   cp eidos-session.png ../../assets/eidos-session.png
   sips -Z 1440 eidos-session.png --out ../../assets/eidos-session-1440.png
   ```

新版本的界面变化后，核对首页编号标记的位置和图注中的版本号。完成后用 `git worktree remove` 删除临时 worktree。
