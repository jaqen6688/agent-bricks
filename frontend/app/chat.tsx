"use client";

/* 【砖 0 阶段可黑盒】聊天界面组件
 *
 * CopilotSidebar = 一个开箱即用的聊天侧边栏（输入框 + 消息列表 + 流式渲染）。
 * 单独拆成 client 组件文件，是为了让 page.tsx 保持服务端组件、并用 Suspense 包住它。
 * 砖 8 会回来定制它（自定义渲染工具结果、generative UI）。
 */
import { CopilotSidebar } from "@copilotkit/react-core/v2";

export function Chat() {
  return <CopilotSidebar />;
}
