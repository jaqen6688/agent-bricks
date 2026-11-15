"use client";

/* 【砖 3 更新】CopilotKit 全局 Provider + thread 会话状态
 *
 * 角色：把"聊天能力"注入整个 React 应用，并持有当前会话（thread）的身份证。
 *
 * 砖 3 的变化：threadId 受控（见下方注释）。
 * 砖 5 的变化：agentId 换成 supervisor_agent（三方同名约束：后端
 * LangGraphAgent(name=...) = 本文件 agentId = route.ts agents 注册表键名；
 * handoff-badge.tsx 里 useAgent({agentId}) 是第四处使用同一名字）。
 *   2. threadId 存在本组件的 useState 里，通过 ThreadStateProvider 下发给
 *      会话面板（thread-panel.tsx）和聊天侧栏（chat.tsx）：
 *      - ThreadPanel 的"新建/切换"本质都是 setThreadId(新的 id)
 *      - chat.tsx 把 threadId 作为受控 prop 传给 CopilotSidebar
 *      - CopilotKit Runtime 把它放进 AG-UI 请求 → 后端 checkpointer 用它读写记忆
 *   ⚠ 为什么 threadId 不直接传给 CopilotKitProvider？v2 的 Provider 不接受这个
 *      prop，受控入口是 CopilotSidebar/CopilotChat 的 threadId prop（tsc 会验证）。
 *
 * Suspense 包裹的原因：CopilotKitProvider 内部读取浏览器时间等动态值，
 * Next 16 的静态预渲染不允许，用 Suspense 把它标记为"客户端再渲染"。
 */
import { Suspense, useEffect, useState } from "react";

import { CopilotKitProvider } from "@copilotkit/react-core/v2";

import { ThreadStateProvider } from "./thread-panel";

export function Providers({ children }: { children: React.ReactNode }) {
  // 当前会话 id。每个浏览器标签页初始随机一个。
  // 注意：不能在 useState 初始化器里直接 crypto.randomUUID()——预渲染（SSR）阶段
  // 没有这个 API 且随机值会造成水合不一致，所以等客户端挂载后再生成
  const [threadId, setThreadId] = useState<string>("");
  useEffect(() => {
    setThreadId(crypto.randomUUID());
  }, []);

  return (
    <Suspense fallback={children}>
      {/* ThreadStateProvider 放在 CopilotKitProvider 外面：thread 状态不依赖
          CopilotKit；否则预渲染时 Provider 挂起、fallback 路径会丢掉上下文 */}
      <ThreadStateProvider threadId={threadId} setThreadId={setThreadId}>
        <CopilotKitProvider runtimeUrl="/api/copilotkit" agentId="supervisor_agent">
          {children}
        </CopilotKitProvider>
      </ThreadStateProvider>
    </Suspense>
  );
}
