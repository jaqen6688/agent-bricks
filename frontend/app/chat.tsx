"use client";

/* 【砖 3 更新】聊天界面组件
 *
 * CopilotSidebar = 一个开箱即用的聊天侧边栏（输入框 + 消息列表 + 流式渲染）。
 * 砖 3 的新增：把受控的 threadId 传进去——切换会话时 sidebar 会让 Runtime
 * 连到对应的 thread（后端 checkpointer 自动恢复该会话的完整上下文）。
 * 砖 8 会回来定制它（自定义渲染工具结果、generative UI）。
 */
import { CopilotSidebar } from "@copilotkit/react-core/v2";

import { useThreadState } from "./thread-panel";

export function Chat() {
  const threadState = useThreadState();
  // 预渲染阶段 threadState 为 null：不传 threadId（sidebar 自己起一个临时会话），
  // 水合后 Providers 接管、换成受控的 threadId
  return <CopilotSidebar threadId={threadState?.threadId || undefined} />;
}
