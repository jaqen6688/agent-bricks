import { Suspense } from "react";

import { ApprovalCard } from "./approval-card";
import { Chat } from "./chat";
import { HandoffBadge } from "./handoff-badge";
import { ThreadPanel } from "./thread-panel";
import { WeatherCard } from "./weather-card";
import { WeatherPrefs } from "./weather-prefs";

/* 首页（服务端组件）：只负责排版。
 * 砖 3 起页面分两块：ThreadPanel（会话管理，见 thread-panel.tsx）+ Chat（聊天侧栏）。
 * 砖 5 新增 HandoffBadge（多 Agent 调度指示条，见 handoff-badge.tsx）。
 * 砖 6 新增 ApprovalCard（人机协同审批卡，见 approval-card.tsx；需把 providers.tsx
 * 的 agentId 改成 hitl_agent 才能触发，作为对照体验用）。
 * 砖 8 新增 WeatherPrefs（天气偏好表单，见 weather-prefs.tsx）+ WeatherCard（工具结果
 * → 天气卡片，见 weather-card.tsx；纯注册 hook 无可见 UI）。两者都只对 genui_agent
 * 生效，需把 providers.tsx 的 agentId 切成 genui_agent 体验，主力 /agui 不变。
 */
export default function Home() {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-4 bg-zinc-50 p-6 dark:bg-black">
      <h1 className="text-3xl font-semibold tracking-tight text-zinc-900 dark:text-zinc-50">
        Agent Bricks
      </h1>
      <p className="text-zinc-600 dark:text-zinc-400">
        砖 5：多 Agent 协作 + 砖 6：人机协同 + 砖 8：Generative UI（工具结果内联渲染）
      </p>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载会话面板…</p>}>
        <ThreadPanel />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载调度指示条…</p>}>
        <HandoffBadge />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载审批组件…</p>}>
        <ApprovalCard />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载天气偏好…</p>}>
        <WeatherPrefs />
      </Suspense>
      {/* WeatherCard 是纯注册 hook（返回 null），但仍必须包 Suspense：
          CopilotKitProvider 在 Next 16 预渲染阶段会挂起，其 fallback={children}
          会提前渲染裸 children——此时 CopilotKitContext 尚未建立。没有自己
          Suspense 边界的 hook 组件（如本组件）会因此在 Provider 之外执行
          useRenderTool → useCopilotKit() 拿到 null 报错。包上边界即被延后到客户端渲染。 */}
      <Suspense fallback={null}>
        <WeatherCard />
      </Suspense>
      <Suspense fallback={<p className="text-sm text-zinc-500">加载聊天组件…</p>}>
        <Chat />
      </Suspense>
    </main>
  );
}
