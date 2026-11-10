import { Suspense } from "react";

import { Chat } from "./chat";

/* 首页（服务端组件）：只负责排版，聊天能力在 <Chat /> 里（见 chat.tsx）。
 * Suspense：聊天组件只能"客户端渲染"，用它标记为动态部分，预渲染时先显示 fallback。
 */
export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 bg-zinc-50 dark:bg-black">
      <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
        Agent Bricks
      </h1>
      <p className="text-zinc-600 dark:text-zinc-400">
        砖 2：工具调用 —— 前端 → CopilotKit Runtime → AG-UI → LangGraph ReAct 循环 + DeepSeek
      </p>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载聊天组件…</p>}>
        <Chat />
      </Suspense>
    </main>
  );
}
