import { createRoot } from "react-dom/client";
import "react-diff-view/style/index.css";
import "katex/dist/katex.min.css";
import { AppShell } from "../src/app/AppShell.js";
import { applyPlatformDataset } from "../src/platform.js";
import { deriveRuntimePresentation } from "../src/session-state.js";
import { applyThemePreference, readThemePreference } from "../src/theme.js";
import "../src/styles.css";

applyPlatformDataset();
applyThemePreference(readThemePreference());

/** Isolated in-memory showcase for the website screenshot. It never contacts a Provider or the filesystem. */
const now = Date.now();
const t = (minutesAgo: number) => now - minutesAgo * 60_000;
const root = "/Users/demo/code/payments-api";
const project = { id: "p-payments", name: "payments-api", workspaceRoot: root, gitAvailable: true };
const session = (id: string, title: string, minutesAgo: number, taskStatus = "completed") => ({
  id, title, workspaceRoot: root, executionMode: "local", project, taskStatus,
  createdAt: t(minutesAgo + 5), updatedAt: t(minutesAgo),
});
const sessions = [
  session("s-refund", "修复退款金额差一分钱", 1),
  session("s-tests", "补齐退款接口的失败路径测试", 48),
  session("s-deps", "升级 httpx 并检查破坏性变更", 180),
  session("s-docs", "整理支付回调的接口说明", 1440),
];
const runId = "r-refund";
const run = { id: runId, sessionId: "s-refund", modelId: "m", status: "succeeded", approvalMode: "manual",
  modelStepCount: 6, createdAt: t(6), startedAt: t(6), updatedAt: t(1), completedAt: t(1), userInput: "" };

const refundDiff = `diff --git a/src/payments/refund.py b/src/payments/refund.py
--- a/src/payments/refund.py
+++ b/src/payments/refund.py
@@ -1,9 +1,11 @@
-from decimal import Decimal
+from decimal import ROUND_HALF_UP, Decimal
 
 from .models import Order
 
 
 def refund_amount(order: Order, ratio):
-    """按比例计算部分退款。"""
-    amount = float(order.paid) * ratio
-    return Decimal(str(round(amount, 2)))
+    """按比例退款，全程以分为单位计算。"""
+    cents = int(order.paid * 100)
+    exact = cents * Decimal(str(ratio))
+    refund = exact.quantize(1, ROUND_HALF_UP)
+    return refund / 100
`;
const testDiff = `diff --git a/tests/test_refund.py b/tests/test_refund.py
new file mode 100644
--- /dev/null
+++ b/tests/test_refund.py
@@ -0,0 +1,14 @@
+from decimal import Decimal
+
+import pytest
+
+from payments.refund import refund_amount
+from tests.factories import order
+
+
+@pytest.mark.parametrize("paid, ratio, expected", [
+    ("19.99", 0.5, "10.00"), ("0.30", 1 / 3, "0.10"),
+    ("100.00", 0.15, "15.00"), ("0.01", 0.5, "0.01"),
+])
+def test_partial_refund_rounds_by_cent(paid, ratio, expected):
+    assert refund_amount(order(paid=Decimal(paid)), ratio) == Decimal(expected)
`;

let ordinal = 0;
const item = (kind: string, minutesAgo: number, extra: Record<string, unknown>) => ({
  id: `i-${++ordinal}`, sessionId: "s-refund", runId, ordinal, kind, status: "completed",
  createdAt: t(minutesAgo), completedAt: t(minutesAgo), ...extra,
});
const tool = (step: number, name: string, minutesAgo: number, args: unknown, result: unknown, extra: Record<string, unknown> = {}) => {
  const id = `c-${ordinal + 1}`;
  return item("tool_call", minutesAgo, { modelStepIndex: step, toolCall: {
    id, itemId: `i-${ordinal + 1}`, modelStepIndex: step, batchOrder: 0, providerCallId: id, toolName: name,
    status: "completed", payloadKind: "function", argumentsJson: JSON.stringify(args),
    resultJson: JSON.stringify(result), startedAt: t(minutesAgo), completedAt: t(minutesAgo), ...extra,
  } });
};
const items = [
  item("user_message", 6, { content: "线上有几笔部分退款比应退金额少了 1 分钱。找出原因，修复它，并补上回归测试。" }),
  item("assistant_message", 5.9, { modelStepIndex: 0, content: "先找到退款金额在哪里计算，再看调用方怎样传入比例。" }),
  tool(0, "search_text", 5.8, { query: "refund_amount" }, { outcome: "ok", data: { query: "refund_amount", matchCount: 6, fileCount: 3, matches: [
    { path: "src/payments/refund.py", line: 6, text: "def refund_amount(order: Order, ratio):" },
    { path: "src/payments/api.py", line: 41, text: "    amount = refund_amount(order, body.ratio)" },
  ] } }),
  tool(1, "read_file", 5.6, { path: "src/payments/refund.py" }, { outcome: "ok", data: { path: "src/payments/refund.py", content: "" } }),
  item("assistant_message", 5.4, { modelStepIndex: 2, content: "原因找到了：`refund_amount` 先把金额转成 `float` 再乘比例，`19.99 × 0.5` 会得到 `9.995` 附近的二进制近似值，四舍五入后少了 1 分。改成以整数分计算，并用 `ROUND_HALF_UP` 明确舍入规则。" }),
  tool(2, "apply_patch", 5.2, { path: "src/payments/refund.py" }, { outcome: "ok", data: { path: "src/payments/refund.py", added: 5, removed: 4 } },
    { changeDiff: refundDiff, approvalStatus: "resolved", approvalDecision: "approve" }),
  tool(3, "apply_patch", 4.6, { path: "tests/test_refund.py" }, { outcome: "ok", data: { path: "tests/test_refund.py", added: 14, removed: 0 } },
    { changeDiff: testDiff, approvalStatus: "resolved", approvalDecision: "approve" }),
  tool(4, "run_shell", 4.1, { command: "uv run pytest tests/test_refund.py -q" }, { outcome: "ok", data: {
    stdout: "....  [100%]\n4 passed in 0.21s\n", stderr: "", exitCode: 0, executionStatus: "exited", outputComplete: true,
  } }, { displayIntent: "运行退款回归测试", displayCommand: "uv run pytest tests/test_refund.py -q" }),
  item("assistant_message", 1, { modelStepIndex: 5, content: [
    "已修复，并通过新增的 4 条回归测试。",
    "",
    "- **原因**：部分退款用 `float` 计算，`19.99` 这类金额乘以比例后出现二进制误差，四舍五入时少了 1 分。",
    "- **修复**：`src/payments/refund.py` 改为以整数分计算，舍入规则固定为 `ROUND_HALF_UP`。",
    "- **测试**：`tests/test_refund.py` 覆盖 19.99 对半退、三分之一、15% 和 1 分钱四种情况。",
    "",
    "调用方 `api.py` 的接口签名没有变化。要不要我再检查一下历史退款记录里受影响的订单？",
  ].join("\n") }),
];
const todos = { runId, itemId: "i-todo", completed: 4, total: 4, items: [
  { content: "定位退款金额的计算位置", status: "completed" },
  { content: "改为以整数分计算", status: "completed" },
  { content: "补充舍入回归测试", status: "completed" },
  { content: "运行定向测试", status: "completed" },
] };
const models = { defaultModelId: "m", models: [{ id: "m", name: "DeepSeek-V4.1", vendor: "DeepSeek", provider: "deepseek",
  url: "https://api.deepseek.com", supportsToolCall: true, supportsImages: false, supportsReasoning: true }] };

const known: Record<string, (...args: never[]) => unknown> = {
  listProjects: async () => ({ items: [{ ...project, createdAt: t(9000), updatedAt: t(1) }] }),
  listSessions: async () => ({ items: sessions }),
  listModels: async () => models,
  readSession: async (id: string) => {
    const found = sessions.find((s) => s.id === id) ?? sessions[0];
    return found.id === "s-refund"
      ? { session: found, runs: [run], items, stepResolutions: [], currentTodoList: todos }
      : { session: found, runs: [], items: [], stepResolutions: [] };
  },
  listSidebarPins: async () => ({ items: [], throughEventId: 0 }),
  listEvents: async () => ({ items: [], throughEventId: 0, hasMore: false }),
  readContextUsage: async () => ({ activeTokens: 23_800, windowTokens: 128_000, percentUsed: 18.6, source: "provider" }),
  readContextDetails: async () => ({ runId, measurement: "unavailable", contextWindowTokens: 128_000, activeTokens: null, sections: [] }),
  listPendingApprovals: async () => [],
  readSessionGitDiff: async () => ({ scope: "working", compareRef: null, baseCommit: "8c41d2e", head: "8c41d2e", dirty: true,
    changedFiles: ["src/payments/refund.py", "tests/test_refund.py"], unifiedDiff: refundDiff + testDiff, diffHash: "showcase",
    truncated: false, additions: 20, deletions: 4, statsIncomplete: false, observedAt: now, fileStats: [
      { path: "src/payments/refund.py", additions: 6, deletions: 4, statsIncomplete: false },
      { path: "tests/test_refund.py", additions: 14, deletions: 0, statsIncomplete: false },
    ] }),
  readSessionGitRemoteStatus: async () => ({ branch: "fix/refund-rounding", remotes: [{ name: "origin" }], upstream: null, ahead: null, behind: null }),
  listRemoteConnections: async () => ({ connections: [] }),
  readProjectGitContext: async () => ({ gitAvailable: true, currentBranch: "fix/refund-rounding", head: "8c41d2e",
    branches: ["main", "fix/refund-rounding"], dirty: true, changedFileCount: 2, repositoryRoot: root }),
  readPersonalization: async () => ({ revision: 1, preferences: {} }),
  goal: async () => ({}),
  team: async () => null,
  readSessionGitStatus: async () => ({ worktreeId: null, branch: "fix/refund-rounding", head: "8c41d2e", baseRef: "main", baseCommit: "8c41d2e",
    dirty: true, stagedCount: 0, unstagedCount: 1, untrackedCount: 1, conflictCount: 0, stagedFiles: [],
    unstagedFiles: ["src/payments/refund.py"], untrackedFiles: ["tests/test_refund.py"], conflictFiles: [], observedAt: now }),
  readResponseActionState: async () => ({ feedback: [], revisions: [] }),
  listQueuedRuns: async () => ({ items: [] }),
  getAppUpdateState: async () => ({ status: "idle" }),
  readBrowserAgentStatus: async () => ({ chromeInstalled: true, running: false, pluginInstalled: false, pluginEnabled: false, resource: "unavailable", granted: false }),
};
window.localStorage.setItem("eidos.sidebarOpen", "true");
window.localStorage.setItem("eidos.lastSessionId", "s-refund");
const missing = new Set<string>();
const absent = new Set(["readInputDraft", "writeInputDraft", "personal"]);
(window as unknown as { showcaseMissing: Set<string> }).showcaseMissing = missing;
window.eidosRuntime = new Proxy(known, {
  get(target, name: string) {
    if (name in target) return target[name];
    if (name === "then" || absent.has(name)) return undefined;
    if (/^on[A-Z]/.test(name)) return () => () => {};
    if (!missing.has(name)) { missing.add(name); console.info("showcase: absent", name); }
    return undefined;
  },
}) as unknown as typeof window.eidosRuntime;

const status = { state: "ready", protocolVersion: 1, runtimeVersion: "showcase", runShell: true,
  modelConfigured: true, storageHealth: { state: "ready" } } as const;
createRoot(document.getElementById("root")!).render(<AppShell runtime={{ status,
  presentation: deriveRuntimePresentation(status), isStorageReady: true,
  restarting: false, restartRuntime: async () => {} }} />);
