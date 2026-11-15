import { Suspense } from "react";

import { Chat } from "./chat";
import { HandoffBadge } from "./handoff-badge";
import { ThreadPanel } from "./thread-panel";

/* 首页（服务端组件）：只负责排版。
 * 砖 3 起页面分两块：ThreadPanel（会话管理，见 thread-panel.tsx）+ Chat（聊天侧栏）。
 * 砖 5 新增 HandoffBadge（多 Agent 调度指示条，见 handoff-badge.tsx）。
 */
export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 bg-zinc-50 p-6 dark:bg-black">
      <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
        Agent Bricks
      </h1>
      <p className="text-zinc-600 dark:text-zinc-400">
        砖 5：多 Agent 协作—— supervisor 调度 + 三个专家子图 + handoff 指示条
      </p>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载会话面板…</p>}>
        <ThreadPanel />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载调度指示条…</p>}>
        <HandoffBadge />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载聊天组件…</p>}>
        <Chat />
      </Suspense>
    </main>
  );
}
