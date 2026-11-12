"use client";

/* 【砖 0 阶段可黑盒】CopilotKit 全局 Provider
 *
 * 角色：把"聊天能力"注入整个 React 应用。包在 layout 最外层之后，
 * 页面里的任何聊天组件都能连上 Runtime。
 *
 * 两个参数：
 *   runtimeUrl —— 告诉它去哪找 Runtime（就是同项目的 /api/copilotkit 路由）
 *   agentId    —— 默认和哪个 agent 对话（当前是砖 2 的 tools_agent，与后端、runtime 三处同名）
 *
 * Suspense 包裹的原因：CopilotKitProvider 内部读取浏览器时间等动态值，
 * Next 16 的静态预渲染不允许，用 Suspense 把它标记为"客户端再渲染"。
 */
import { Suspense } from "react";

import { CopilotKitProvider } from "@copilotkit/react-core/v2";

export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <Suspense fallback={children}>
      <CopilotKitProvider runtimeUrl="/api/copilotkit" agentId="tools_agent">
        {children}
      </CopilotKitProvider>
    </Suspense>
  );
}
