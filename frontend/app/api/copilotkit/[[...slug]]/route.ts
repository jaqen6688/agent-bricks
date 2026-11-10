/* 【砖 0 阶段可黑盒】CopilotKit Runtime 路由（Next.js 服务端）
 *
 * 角色：前端和后端之间的"中转站"。
 *   聊天组件(CopilotSidebar) → 本路由(/api/copilotkit) → 后端 AG-UI 端点(/agui)
 *
 * 为什么不直连后端？CopilotRuntime 提供线程管理、agent 注册表等能力，
 * 前端组件只认识 Runtime，不直接认识我们的 FastAPI。
 *
 * 平时不需要动这个文件。唯一要记住的：agents 里的键名 echo_agent
 * 必须和后端 LangGraphAgent(name="echo_agent") 一致。
 */
import { HttpAgent } from "@ag-ui/client";
import { CopilotRuntime, createCopilotRuntimeHandler } from "@copilotkit/runtime/v2";

// 后端 FastAPI 的 AG-UI 端点（agent-bricks backend）
const agentUrl = process.env.AGENT_BACKEND_URL || "http://localhost:8000/agui";

const runtime = new CopilotRuntime({
  agents: {
    // 与后端 LangGraphAgent(name="chat_agent") 保持一致（砖 1：接 LLM 的最小 Agent）
    chat_agent: new HttpAgent({ url: agentUrl }),
  },
  // 单机学习环境：开放 threads 访问（多用户部署时应改用 identifyUser 按用户隔离）
  threads: { access: "open" },
});

const handler = createCopilotRuntimeHandler({
  runtime,
  basePath: "/api/copilotkit",
});

export const GET = handler;
export const POST = handler;
export const PATCH = handler;
export const DELETE = handler;
