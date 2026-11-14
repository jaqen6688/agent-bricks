"use client";

/* 【砖 3 新增】会话面板：新建 / 切换 / 历史会话列表 + 消息数展示（前端热身）
 *
 * 角色：thread 会话的"遥控器"。数据流：
 *   后端 GET /threads（读 Postgres checkpointer）→ 本组件的 /api/threads 代理 → 列表 UI
 *   用户点击某个会话 → setThreadId(选中 id) → 受控 threadId 一路传到后端
 *
 * 两个关键理解：
 *   1. thread_id 是三方共享的"会话身份证"：前端生成 → CopilotKit Runtime →
 *      AG-UI 请求体 → 后端 checkpointer 用它读写记忆。三方用的必须是同一个 id。
 *   2. 切换会话后，后端 graph 会自动恢复该 thread 的完整历史（checkpointer 的功劳），
 *      agent "记得"之前的对话——这正是本砖要验证的核心行为。
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";

// 后端 /threads 返回的单条会话摘要（与 app/core/db.py 的 list_threads_summary 对应）
type ThreadSummary = {
  thread_id: string;
  message_count: number;
};

// threadId 状态上下文：threadId 本身由 providers.tsx 持有（作为受控 prop 传给
// CopilotKitProvider），本上下文只负责把"读/改"能力透传给会话面板
const ThreadStateContext = createContext<{
  threadId: string;
  setThreadId: (id: string) => void;
} | null>(null);

export function ThreadStateProvider({
  threadId,
  setThreadId,
  children,
}: {
  threadId: string;
  setThreadId: (id: string) => void;
  children: React.ReactNode;
}) {
  return (
    <ThreadStateContext.Provider value={{ threadId, setThreadId }}>
      {children}
    </ThreadStateContext.Provider>
  );
}

export function useThreadState() {
  // 容忍空上下文：预渲染（SSR）时 Providers 的 Suspense 走 fallback 路径，
  // 此时没有 ThreadStateProvider——组件用 null 自行降级，水合后恢复正常
  return useContext(ThreadStateContext);
}

export function ThreadPanel() {
  const threadState = useThreadState();
  // 预渲染阶段没有上下文：渲染占位（水合后由真实 Provider 接管）
  if (!threadState) return <section className="h-40 w-full max-w-md" aria-hidden />;
  const { threadId, setThreadId } = threadState;
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [loading, setLoading] = useState(false);

  // 从后端拉会话列表（经 /api/threads 代理，见 app/api/threads/route.ts）
  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/threads");
      const data = await res.json();
      setThreads(data.threads ?? []);
    } finally {
      setLoading(false);
    }
  }, []);

  // 切换会话、以及每 5 秒轮询一次（新消息会让 message_count 变化——前端热身的展示字段）
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 5000);
    return () => clearInterval(timer);
  }, [refresh, threadId]);

  // 新建会话 = 换一个全新的 thread_id（后端查不到历史，自然就是全新对话）
  const startNewThread = () => setThreadId(crypto.randomUUID());

  const current = threads.find((t) => t.thread_id === threadId);

  return (
    <section className="w-full max-w-md rounded-lg border border-zinc-200 bg-white p-3 text-sm dark:border-zinc-800 dark:bg-zinc-900">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="font-semibold text-zinc-900 dark:text-zinc-50">会话（砖 3：记忆）</h2>
        <div className="flex gap-2">
          <button
            onClick={refresh}
            className="rounded border border-zinc-300 px-2 py-0.5 text-xs hover:bg-zinc-100 dark:border-zinc-700 dark:hover:bg-zinc-800"
          >
            {loading ? "刷新中…" : "刷新"}
          </button>
          <button
            onClick={startNewThread}
            className="rounded bg-zinc-900 px-2 py-0.5 text-xs text-white hover:bg-zinc-700 dark:bg-zinc-100 dark:text-zinc-900 dark:hover:bg-zinc-300"
          >
            新建会话
          </button>
        </div>
      </div>

      <p className="mb-2 text-xs text-zinc-500">
        当前 thread：<span className="font-mono">{threadId.slice(0, 8)}…</span>
        {current ? `（${current.message_count} 条消息）` : "（新会话，尚无消息）"}
        —— 这个数字来自后端 Postgres，重启后端也不丢
      </p>

      <ul className="max-h-40 space-y-1 overflow-y-auto">
        {threads.length === 0 && (
          <li className="text-xs text-zinc-400">还没有历史会话，先去右边聊两句</li>
        )}
        {threads.map((t) => (
          <li key={t.thread_id}>
            <button
              onClick={() => setThreadId(t.thread_id)}
              className={`flex w-full items-center justify-between rounded px-2 py-1 text-left text-xs ${
                t.thread_id === threadId
                  ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900"
                  : "hover:bg-zinc-100 dark:hover:bg-zinc-800"
              }`}
            >
              <span className="font-mono">{t.thread_id.slice(0, 8)}…</span>
              <span>{t.message_count} 条消息</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
